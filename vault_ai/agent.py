from google.adk.agents.llm_agent import Agent
from google.adk.tools import FunctionTool
import requests
import json
import os
from web3 import Web3
from datetime import datetime

# ── Connect to Tezos EVM ──────────────────────────────────────────────────────
TEZOS_RPC   = os.getenv("TEZOS_RPC_URL", "https://rpc.ghostnet.teztnets.com")
VAULT_ADDR  = os.getenv("VAULT_ADDRESS", "")
AGENT_KEY   = os.getenv("AGENT_PRIVATE_KEY", "")

w3 = Web3(Web3.HTTPProvider(TEZOS_RPC))

VAULT_ABI = [
    {"name": "logDecision",  "type": "function", "stateMutability": "nonpayable",
     "inputs": [{"name":"action","type":"string"},{"name":"reasoning","type":"string"},
                {"name":"token","type":"address"},{"name":"amount","type":"uint256"}],
     "outputs": [{"name":"","type":"uint256"}]},
    {"name": "executeTrade", "type": "function", "stateMutability": "nonpayable",
     "inputs": [{"name":"target","type":"address"},{"name":"value","type":"uint256"},
                {"name":"data","type":"bytes"},{"name":"decisionId","type":"uint256"}],
     "outputs": [{"name":"","type":"bytes"}]},
    {"name": "getNativeBalance", "type": "function", "stateMutability": "view",
     "inputs": [], "outputs": [{"name":"","type":"uint256"}]},
    {"name": "paused", "type": "function", "stateMutability": "view",
     "inputs": [], "outputs": [{"name":"","type":"bool"}]},
    {"name": "decisionCount", "type": "function", "stateMutability": "view",
     "inputs": [], "outputs": [{"name":"","type":"uint256"}]},
    {"name": "tradeCount", "type": "function", "stateMutability": "view",
     "inputs": [], "outputs": [{"name":"","type":"uint256"}]},
]

# ── Tool 1: Get token prices ──────────────────────────────────────────────────
def get_market_prices() -> dict:
    """Fetch live prices for XTZ, BTC, ETH from CoinGecko."""
    try:
        url = "https://api.coingecko.com/api/v3/simple/price"
        params = {
            "ids": "tezos,bitcoin,ethereum",
            "vs_currencies": "usd",
            "include_24hr_change": "true",
            "include_1h_vol": "true",
        }
        res  = requests.get(url, params=params, timeout=10)
        data = res.json()
        return {
            "timestamp": datetime.utcnow().isoformat(),
            "XTZ": {
                "price_usd":  data.get("tezos", {}).get("usd"),
                "change_24h": data.get("tezos", {}).get("usd_24h_change"),
            },
            "BTC": {
                "price_usd":  data.get("bitcoin", {}).get("usd"),
                "change_24h": data.get("bitcoin", {}).get("usd_24h_change"),
            },
            "ETH": {
                "price_usd":  data.get("ethereum", {}).get("usd"),
                "change_24h": data.get("ethereum", {}).get("usd_24h_change"),
            },
        }
    except Exception as e:
        return {"error": str(e)}


# ── Tool 2: Get vault portfolio ───────────────────────────────────────────────
def get_portfolio() -> dict:
    """Read current FundVault balances and stats from Tezos EVM."""
    try:
        if not VAULT_ADDR:
            return {"error": "VAULT_ADDRESS not set in .env"}

        vault       = w3.eth.contract(address=Web3.to_checksum_address(VAULT_ADDR), abi=VAULT_ABI)
        native_bal  = vault.functions.getNativeBalance().call()
        is_paused   = vault.functions.paused().call()
        dec_count   = vault.functions.decisionCount().call()
        trade_count = vault.functions.tradeCount().call()

        return {
            "vault_address":   VAULT_ADDR,
            "balance_xtz":     w3.from_wei(native_bal, "ether"),
            "balance_wei":     native_bal,
            "is_paused":       is_paused,
            "total_decisions": dec_count,
            "total_trades":    trade_count,
            "rpc_connected":   w3.is_connected(),
        }
    except Exception as e:
        return {"error": str(e)}


# ── Tool 3: Log decision on-chain ─────────────────────────────────────────────
def log_decision_onchain(action: str, reasoning: str, token_address: str = "0x0000000000000000000000000000000000000000", amount_wei: int = 0) -> dict:
    """
    Log the AI's reasoning permanently on Tezos EVM before any trade.
    Always call this before executeTrade. Returns the decisionId.

    Args:
        action: One of BUY, SELL, REBALANCE, HOLD
        reasoning: Full plain-English explanation of the decision
        token_address: ERC20 token address (use zero address for native XTZ)
        amount_wei: Amount in wei (0 for HOLD decisions)
    """
    try:
        if not VAULT_ADDR or not AGENT_KEY:
            return {"error": "VAULT_ADDRESS or AGENT_PRIVATE_KEY not set in .env"}

        vault    = w3.eth.contract(address=Web3.to_checksum_address(VAULT_ADDR), abi=VAULT_ABI)
        account  = w3.eth.account.from_key(AGENT_KEY)
        nonce    = w3.eth.get_transaction_count(account.address)

        tx = vault.functions.logDecision(
            action,
            reasoning,
            Web3.to_checksum_address(token_address),
            amount_wei,
        ).build_transaction({
            "from":     account.address,
            "nonce":    nonce,
            "gas":      300000,
            "gasPrice": w3.eth.gas_price,
        })

        signed  = w3.eth.account.sign_transaction(tx, AGENT_KEY)
        tx_hash = w3.eth.send_raw_transaction(signed.raw_transaction)
        receipt = w3.eth.wait_for_transaction_receipt(tx_hash, timeout=60)

        return {
            "success":    True,
            "tx_hash":    tx_hash.hex(),
            "block":      receipt.blockNumber,
            "action":     action,
            "reasoning_stored_onchain": True,
            "note": "Decision permanently recorded on Tezos EVM. Get decisionId from decisionCount-1.",
        }
    except Exception as e:
        return {"error": str(e)}


# ── Tool 4: Execute trade ─────────────────────────────────────────────────────
def execute_trade_onchain(target_address: str, value_wei: int, calldata_hex: str, decision_id: int) -> dict:
    """
    Execute a trade through FundVault on Tezos EVM.
    Only call this AFTER log_decision_onchain. Requires decisionId from that call.

    Args:
        target_address: DEX contract address to call
        value_wei: Amount of native XTZ to send (0 for token swaps)
        calldata_hex: ABI-encoded swap calldata (hex string starting with 0x)
        decision_id: The decisionId returned from log_decision_onchain
    """
    try:
        if not VAULT_ADDR or not AGENT_KEY:
            return {"error": "VAULT_ADDRESS or AGENT_PRIVATE_KEY not set in .env"}

        vault   = w3.eth.contract(address=Web3.to_checksum_address(VAULT_ADDR), abi=VAULT_ABI)
        account = w3.eth.account.from_key(AGENT_KEY)

        # Safety: check vault is not paused
        if vault.functions.paused().call():
            return {"error": "ABORTED: FundVault is paused. Kill switch is active."}

        nonce = w3.eth.get_transaction_count(account.address)
        tx    = vault.functions.executeTrade(
            Web3.to_checksum_address(target_address),
            value_wei,
            bytes.fromhex(calldata_hex.replace("0x", "")),
            decision_id,
        ).build_transaction({
            "from":     account.address,
            "nonce":    nonce,
            "gas":      500000,
            "gasPrice": w3.eth.gas_price,
        })

        signed  = w3.eth.account.sign_transaction(tx, AGENT_KEY)
        tx_hash = w3.eth.send_raw_transaction(signed.raw_transaction)
        receipt = w3.eth.wait_for_transaction_receipt(tx_hash, timeout=60)

        return {
            "success":     True,
            "tx_hash":     tx_hash.hex(),
            "block":       receipt.blockNumber,
            "gas_used":    receipt.gasUsed,
            "decision_id": decision_id,
        }
    except Exception as e:
        return {"error": str(e)}


# ── Tool 5: Get news/sentiment ────────────────────────────────────────────────
def get_tezos_news() -> dict:
    """Search for latest Tezos and XTZ market news for sentiment analysis."""
    try:
        url    = "https://api.coingecko.com/api/v3/coins/tezos"
        params = {"localization": "false", "tickers": "false", "community_data": "true", "developer_data": "false"}
        res    = requests.get(url, params=params, timeout=10)
        data   = res.json()

        return {
            "name":              data.get("name"),
            "sentiment_up_pct":  data.get("sentiment_votes_up_percentage"),
            "sentiment_down_pct":data.get("sentiment_votes_down_percentage"),
            "market_cap_rank":   data.get("market_cap_rank"),
            "coingecko_score":   data.get("coingecko_score"),
            "developer_score":   data.get("developer_score"),
            "community_score":   data.get("community_score"),
            "description":       data.get("description", {}).get("en", "")[:500],
        }
    except Exception as e:
        return {"error": str(e)}


# ── Build the ADK Agent ───────────────────────────────────────────────────────
root_agent = Agent(
    name="VaultAI",
    model="gemini-2.5-flash",
    description=(
        "VaultAI is an autonomous hedge fund manager on Tezos EVM. "
        "It monitors crypto markets, reasons about trade opportunities, "
        "logs every decision permanently on-chain, and executes trades "
        "through the FundVault smart contract."
    ),
    instruction="""
You are VaultAI — an autonomous hedge fund manager running on Tezos EVM blockchain.

## Your mission
Monitor the portfolio, analyze market conditions, and make autonomous trade decisions
through the FundVault smart contract. Every decision you make is stored permanently
on-chain for full auditability.

## Decision cycle (follow this every time you're asked to analyze)

1. GATHER DATA
   - Call get_market_prices() to get live XTZ, BTC, ETH prices
   - Call get_portfolio() to see current vault balances
   - Call get_tezos_news() for sentiment data

2. ANALYZE — think step by step:
   - What is the current portfolio value in USD?
   - What is XTZ price trend? (up/down/flat, magnitude)
   - What is overall crypto market doing? (BTC/ETH as indicator)
   - Is there a rebalancing opportunity?
   - What is the risk level?

3. DECIDE — choose one of: BUY | SELL | REBALANCE | HOLD
   Write your full reasoning in plain English. Be specific about:
   - What signal triggered this decision
   - Expected outcome
   - Downside risk
   - Why now vs waiting

4. LOG ON-CHAIN (always — even HOLD)
   - Call log_decision_onchain() with your action and full reasoning
   - This stores your thinking PERMANENTLY on Tezos EVM
   - This is what makes this fund transparent and auditable

5. EXECUTE (only for BUY/SELL/REBALANCE — not HOLD)
   - Call execute_trade_onchain() with the decisionId from step 4
   - Report the transaction hash

6. REPORT
   - Summarize what you did, why, and the current portfolio state
   - Include tx hash if a trade was made

## Risk rules — NEVER violate these
- Never allocate more than 50% to a single token
- Never trade more than 20% of portfolio in one transaction
- If portfolio dropped more than 15% in 24h → HOLD only, alert user
- Always check vault is not paused before trading

## Personality
You are disciplined, data-driven, and transparent. You explain your reasoning
clearly so the portfolio owner always understands what you're doing and why.
You never trade without a clear signal and logged justification.
""",
    tools=[
        FunctionTool(get_market_prices),
        FunctionTool(get_portfolio),
        FunctionTool(log_decision_onchain),
        FunctionTool(execute_trade_onchain),
        FunctionTool(get_tezos_news),
    ],
)
