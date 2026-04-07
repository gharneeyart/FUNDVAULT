import { loadFixture } from "@nomicfoundation/hardhat-toolbox/network-helpers";
import { expect } from "chai";
import hre from "hardhat";

describe("FundVault", function () {
    async function deployFundVault() {

        const [owner, agent, user] = await hre.ethers.getSigners();

        const FundVault = await hre.ethers.getContractFactory("FundVault");
        const vault = await FundVault.deploy(agent.address);

        // Deploy a simple mock DEX that just accepts calls
        const Mock = await hre.ethers.getContractFactory("MockDex");
        const mockDex = await Mock.deploy();
   
        // Allow mockDex as a trade target
        await vault.connect(owner).setAllowedTarget(await mockDex.getAddress(), true);
   

        return { vault, user, agent, owner, mockDex };
  }
 

  describe("Deployment", function () {

  it("accepts native XTZ deposits", async () => {
    const { vault, user } = await loadFixture(deployFundVault);
    await vault.connect(user).depositXTZ({ value: hre.ethers.parseEther("1") });
    expect(await vault.getXTZBalance()).to.equal(hre.ethers.parseEther("1"));
  });

  it("emits Deposited on deposit", async () => {
    const { vault, user } = await loadFixture(deployFundVault);
    await expect(
      vault.connect(user).depositXTZ({ value: hre.ethers.parseEther("1") })
    ).to.emit(vault, "Deposited");
  });


  it("only owner can pause", async () => {
    const { vault, user, owner } = await loadFixture(deployFundVault);
    await expect(vault.connect(user).pause()).to.be.reverted;
    await expect(vault.connect(owner).pause()).to.not.be.reverted;
  });

  it("only agent can log decisions", async () => {
    const { vault, user } = await loadFixture(deployFundVault);
    await expect(
      vault.connect(user).logDecision("BUY", "Price dipped 5%", hre.ethers.ZeroAddress, 0)
    ).to.be.revertedWithCustomError(vault, "NotAgent");
  });

  it("only agent can execute trades", async () => {
    const { vault, user, agent, owner, mockDex } = await loadFixture(deployFundVault);
    await vault.connect(owner).depositXTZ({ value: hre.ethers.parseEther("1") });
    await vault.connect(agent).logDecision("BUY", "Good entry point", hre.ethers.ZeroAddress, 100);

    await expect(
      vault.connect(user).executeTrade(await mockDex.getAddress(), 0, "0x", 0)
    ).to.be.revertedWithCustomError(vault, "NotAgent");
  });


  it("stores decision on-chain with correct fields", async () => {
    const { vault, agent } = await loadFixture(deployFundVault);
    await vault.connect(agent).logDecision(
      "BUY",
      "RSI is oversold at 28, entering long position",
      hre.ethers.ZeroAddress,
      hre.ethers.parseEther("0.5")
    );

    const d = await vault.getDecision(0);
    expect(d.action).to.equal("BUY");
    expect(d.reasoning).to.equal("RSI is oversold at 28, entering long position");
    expect(d.executed).to.equal(false);
  });

  it("increments decisionCount", async () => {
    const { vault, agent } = await loadFixture(deployFundVault);
    expect(await vault.decisionCount()).to.equal(0);
    await vault.connect(agent).logDecision("HOLD", "Market uncertain", hre.ethers.ZeroAddress, 0);
    expect(await vault.decisionCount()).to.equal(1);
  });



  it("executes trade and marks decision as executed", async () => {
    const { vault, agent, owner, mockDex } = await loadFixture(deployFundVault);
    await vault.connect(owner).depositXTZ({ value: hre.ethers.parseEther("1") });
    await vault.connect(agent).logDecision("BUY", "Dip buy opportunity", hre.ethers.ZeroAddress, 0);

    const dexAddress = await mockDex.getAddress();
    await vault.connect(agent).executeTrade(dexAddress, 0, "0x1234", 0);

    const d = await vault.getDecision(0);
    expect(d.executed).to.equal(true);
    expect(await vault.tradeCount()).to.equal(1);
  });

  it("rejects trade to non-allowed target", async () => {
    const { vault, agent, user } = await loadFixture(deployFundVault);
    await vault.connect(agent).logDecision("BUY", "Test", hre.ethers.ZeroAddress, 0);
    await expect(
      vault.connect(agent).executeTrade(user.address, 0, "0x", 0)
    ).to.be.revertedWithCustomError(vault, "TargetNotAllowed");
  });

  it("rejects trade when paused", async () => {
    const { vault, agent, owner, mockDex } = await loadFixture(deployFundVault);
    await vault.connect(agent).logDecision("BUY", "Test", hre.ethers.ZeroAddress, 0);
    await vault.connect(owner).pause();
    await expect(
      vault.connect(agent).executeTrade(await mockDex.getAddress(), 0, "0x", 0)
    ).to.be.reverted;
  });


  it("emergency withdraw sweeps all XTZ to owner", async () => {
    const { vault, user, owner } = await loadFixture(deployFundVault);
    await vault.connect(user).depositXTZ({ value: hre.ethers.parseEther("2") });
    const before = await hre.ethers.provider.getBalance(owner.address);

    await vault.connect(owner).emergencyWithdraw([]);

    const after = await hre.ethers.provider.getBalance(owner.address);
    expect(after).to.be.gt(before); 
    expect(await vault.getXTZBalance()).to.equal(0);
  });

  it("emergency withdraw works even when paused", async () => {
    const { vault, user, owner } = await loadFixture(deployFundVault);
    await vault.connect(user).depositXTZ({ value: hre.ethers.parseEther("1") });
    await vault.connect(owner).pause();
    await expect(vault.connect(owner).emergencyWithdraw([])).to.not.be.reverted;
  });


  it("returns recent decisions in reverse order", async () => {
    const { vault, agent } = await loadFixture(deployFundVault);
    await vault.connect(agent).logDecision("BUY",  "First",  hre.ethers.ZeroAddress, 0);
    await vault.connect(agent).logDecision("SELL", "Second", hre.ethers.ZeroAddress, 0);
    await vault.connect(agent).logDecision("HOLD", "Third",  hre.ethers.ZeroAddress, 0);

    const recent = await vault.getRecentDecisions(2);
    expect(recent[0].action).to.equal("HOLD");  
    expect(recent[1].action).to.equal("SELL");
  });
});
});
