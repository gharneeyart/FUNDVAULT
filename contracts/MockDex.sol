// SPDX-License-Identifier: MIT
pragma solidity ^0.8.30;

contract MockDex {
    event Called(address caller, uint256 value, bytes data, uint256 timestamp);

    fallback() external payable {
        emit Called(msg.sender, msg.value, msg.data, block.timestamp);
    }

    receive() external payable {}
}
