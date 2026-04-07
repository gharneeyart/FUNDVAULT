import { HardhatUserConfig } from "hardhat/config";
import "@nomicfoundation/hardhat-toolbox";
require("dotenv").config();

const { TEZOS_RPC_URL, PRIVATE_KEY } = process.env;

const config: HardhatUserConfig = {
  solidity: "0.8.30",
  networks: {
    liskSepolia: {
      url: `${TEZOS_RPC_URL}`,
      accounts: [`0x${PRIVATE_KEY}`],
      chainId: 127823,
    }
  },
};

export default config;
