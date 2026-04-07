import { buildModule } from "@nomicfoundation/hardhat-ignition/modules";


const FundVaultModule = buildModule("FundVaultModule", (m) => {


  const vault = m.contract("FundVault", ["0x01E4e1dd736ABeE77F220dCf5fFa409Bbdc3f3Dc"] );

  return { vault };
});

export default FundVaultModule;
