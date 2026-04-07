import { buildModule } from "@nomicfoundation/hardhat-ignition/modules";


const MockDexModule = buildModule("MockDexModule", (m) => {


  const mockDex = m.contract("MockDex");

  return { mockDex };
});

export default MockDexModule;
