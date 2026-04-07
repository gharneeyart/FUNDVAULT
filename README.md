# Sample Hardhat Project

This project demonstrates a basic Hardhat use case. It comes with a sample contract, a test for that contract, and a Hardhat Ignition module that deploys that contract.

Try running some of the following tasks:

```shell
npx hardhat help
npx hardhat test
REPORT_GAS=true npx hardhat test
npx hardhat node
npx hardhat ignition deploy ./ignition/modules/Lock.ts
```

Perfect — Qwen3 Coder 30B is actually a great choice for this project since your agent will be writing and reasoning about blockchain code. Load it in LM Studio's Local Server and start the server, then run these commands:
Step 1 — Point OpenClaw to LM Studio:
bashopenclaw config set agents.defaults.model.primary "openai/qwen3-coder-30b-a3b-instruct"
openclaw config set env.OPENAI_API_KEY "lm-studio"
openclaw config set env.OPENAI_BASE_URL "http://localhost:1234/v1"
openclaw daemon restart
Step 2 — Open the TUI and test it:
bashopenclaw tui
Then type:
Hello! Are you online? What model are you?

One thing to confirm — in LM Studio's Local Server tab, make sure:

Server is Started (green)
Port is 1234
The Qwen model is loaded (selected in the model dropdown at the top)

Share what the TUI says back and we'll move straight to installing the fund-vault skill.