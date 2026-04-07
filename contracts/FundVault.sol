// SPDX-License-Identifier: MIT
pragma solidity ^0.8.30;

import "@openzeppelin/contracts/access/Ownable.sol";
import "@openzeppelin/contracts/utils/Pausable.sol";
import "@openzeppelin/contracts/utils/ReentrancyGuard.sol";
import "@openzeppelin/contracts/token/ERC20/IERC20.sol";
import "@openzeppelin/contracts/token/ERC20/utils/SafeERC20.sol";

/**
 * @title FundVault
 * @notice Autonomous AI Hedge Fund on Tezos EVM
 * @dev Owner = human. Agent = AI wallet. Only agent executes trades.
 *      Every trade and AI reasoning is logged permanently on-chain.
 */
contract FundVault is Ownable, Pausable, ReentrancyGuard {
    using SafeERC20 for IERC20;

    error NotAgent(address caller);
    error NotOwnerOrAgent(address caller);
    error ZeroAddress();
    error ZeroAmount();
    error InsufficientBalance();
    error WithdrawalFailed();
    error TargetNotAllowed(address target);
    error InvalidDecisionId();
    error AlreadyExecuted();
    error TradeFailed();
    error EmptyAction();
    error EmptyReasoning();
    error DecisionNotFound();

    address public agent;
    uint256 public tradeCount;
    uint256 public decisionCount;

    struct Decision {
        uint256 timestamp;
        string  action;     
        string  reasoning;   
        address token;       
        uint256 amount;      
        bool    executed;  
    }

    mapping(uint256 => Decision) public decisions;
    mapping(address => bool) public allowedTargets;

    event AgentUpdated(address indexed oldAgent, address indexed newAgent);
    event Deposited(address indexed from, address indexed token, uint256 amount);
    event Withdrawn(address indexed to, address indexed token, uint256 amount);
    event TradeExecuted(
        uint256 indexed tradeId,
        address indexed target,
        uint256 value,
        bytes   data
    );
    event DecisionLogged(
        uint256 indexed decisionId,
        string  action,
        string  reasoning,
        address token,
        uint256 amount
    );
    event TargetAllowed(address indexed target, bool allowed);
    event EmergencyWithdraw(address indexed token, uint256 amount);

    modifier onlyAgent() {
        require(msg.sender == agent, NotAgent(msg.sender));
        _;
    }

    modifier onlyAuthorized() {
        require(
            msg.sender == owner() || msg.sender == agent,
            NotOwnerOrAgent(msg.sender)
        );
        _;
    }

    constructor(address _agent) Ownable(msg.sender) {
        require(_agent != address(0), ZeroAddress());
        agent = _agent;
        emit AgentUpdated(address(0), _agent);
    }

    function depositXTZ() external payable {
        require(msg.value > 0, ZeroAmount());
        emit Deposited(msg.sender, address(0), msg.value);
    }

    function depositToken(address token, uint256 amount) external nonReentrant {
        require(amount > 0, ZeroAmount());
        IERC20(token).safeTransferFrom(msg.sender, address(this), amount);
        emit Deposited(msg.sender, token, amount);
    }

    function withdrawXTZ(uint256 amount) external onlyOwner nonReentrant {
        require(amount <= address(this).balance, InsufficientBalance());
        (bool success, ) = owner().call{value: amount}("");
        require(success, WithdrawalFailed());
        emit Withdrawn(owner(), address(0), amount);
    }

    function withdrawToken(address token, uint256 amount) external onlyOwner nonReentrant {
        IERC20(token).safeTransfer(owner(), amount);
        emit Withdrawn(owner(), token, amount);
    }

    function getXTZBalance() external view returns (uint256) {
        return address(this).balance;
    }

    function getTokenBalance(address token) external view returns (uint256) {
        return IERC20(token).balanceOf(address(this));
    }

    /**
     * @notice Execute a trade — only the AI agent can call this
     * @dev    Calls an allowed DEX/DeFi target with arbitrary calldata.
     *         The agent must log a decision first (see logDecision).
     *         Contract must not be paused.
     *
     * @param target      DEX/DeFi contract to call (must be in allowedTargets)
     * @param value       Native XTZ to send with the call (can be 0)
     * @param data        ABI-encoded function call (e.g. swap calldata)
     * @param decisionId  ID of the prior logDecision() call justifying this trade
     */
    function executeTrade(
        address target,
        uint256 value,
        bytes calldata data,
        uint256 decisionId
    ) external onlyAgent whenNotPaused nonReentrant returns (bytes memory result) {
        require(allowedTargets[target], TargetNotAllowed(target));
        require(value <= address(this).balance, InsufficientBalance());
        require(decisionId < decisionCount, InvalidDecisionId());
        require(!decisions[decisionId].executed, AlreadyExecuted());

        decisions[decisionId].executed = true;

        uint256 id = tradeCount++;
        (bool success, bytes memory ret) = target.call{value: value}(data);
        require(success, TradeFailed());

        emit TradeExecuted(id, target, value, data);
        return ret;
    }

    function logDecision(
        string calldata action,
        string calldata reasoning,
        address token,
        uint256 amount
    ) external onlyAgent whenNotPaused returns (uint256 id) {
        require(bytes(action).length > 0, EmptyAction());
        require(bytes(reasoning).length > 0, EmptyReasoning());

        id = decisionCount++;
        decisions[id] = Decision({
            timestamp: block.timestamp,
            action:    action,
            reasoning: reasoning,
            token:     token,
            amount:    amount,
            executed:  false
        });

        emit DecisionLogged(id, action, reasoning, token, amount);
    }

    function getDecision(uint256 id) external view returns (Decision memory) {
        require(id < decisionCount, DecisionNotFound());
        return decisions[id];
    }

    function getRecentDecisions(uint256 n) external view returns (Decision[] memory) {
        uint256 count = decisionCount;
        uint256 len   = n < count ? n : count;
        Decision[] memory result = new Decision[](len);
        for (uint256 i = 0; i < len; i++) {
            result[i] = decisions[count - 1 - i];
        }
        return result;
    }


    function pause() external onlyOwner {
        _pause();
    }

    function unpause() external onlyOwner {
        _unpause();
    }


    function emergencyWithdraw(address[] calldata tokens) external onlyOwner nonReentrant {

        uint256 xtzBal = address(this).balance;
        if (xtzBal > 0) {
            (bool success, ) = owner().call{value: xtzBal}("");
            require(success, WithdrawalFailed());
            emit EmergencyWithdraw(address(0), xtzBal);
        }

        for (uint256 i = 0; i < tokens.length; i++) {
            uint256 bal = IERC20(tokens[i]).balanceOf(address(this));
            if (bal > 0) {
                IERC20(tokens[i]).safeTransfer(owner(), bal);
                emit EmergencyWithdraw(tokens[i], bal);
            }
        }
    }

    function setAgent(address _agent) external onlyOwner {
        require(_agent != address(0), ZeroAddress());
        emit AgentUpdated(agent, _agent);
        agent = _agent;
    }

    function setAllowedTarget(address target, bool allowed) external onlyOwner {
        allowedTargets[target] = allowed;
        emit TargetAllowed(target, allowed);
    }

    receive() external payable {
        emit Deposited(msg.sender, address(0), msg.value);
    }
}
