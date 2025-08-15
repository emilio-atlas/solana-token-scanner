# Helius Solana RPC API Documentation

Complete documentation for all Helius HTTP/RPC and WebSocket methods for interacting with the Solana blockchain.

## Base URLs

| Type | Mainnet | Devnet |
|------|---------|--------|
| **HTTP RPC** | `https://mainnet.helius-rpc.com/?api-key=YOUR_API_KEY` | `https://devnet.helius-rpc.com/?api-key=YOUR_API_KEY` |
| **WebSocket** | `wss://mainnet.helius-rpc.com/?api-key=YOUR_API_KEY` | `wss://devnet.helius-rpc.com/?api-key=YOUR_API_KEY` |
| **Enhanced WS** | `wss://atlas-mainnet.helius-rpc.com/?api-key=YOUR_API_KEY` | `wss://atlas-devnet.helius-rpc.com/?api-key=YOUR_API_KEY` |

## Getting Started

- [Authentication](./authentication.md) - Secure your API requests with your API key
- [Endpoints](./endpoints.md) - All RPC and API endpoint URLs

---

## HTTP RPC Methods

### Account Information

| Method | Description |
|--------|-------------|
| [getAccountInfo](./getaccountinfo.md) | Retrieves information about an account |
| [getMultipleAccounts](./getmultipleaccounts.md) | Retrieves information about multiple accounts |
| [getProgramAccounts](./getprogramaccounts.md) | Returns all accounts owned by a program |
| [getBalance](./getbalance.md) | Returns the lamport balance of an account |
| [getMinimumBalanceForRentExemption](./getminimumbalanceforrentexemption.md) | Returns minimum balance for rent exemption |
| [getLargestAccounts](./getlargestaccounts.md) | Returns the 20 largest accounts |

### Block Information

| Method | Description |
|--------|-------------|
| [getBlock](./getblock.md) | Returns block identity and transaction information |
| [getBlocks](./getblocks.md) | Returns confirmed blocks between two slots |
| [getBlocksWithLimit](./getblockswithlimit.md) | Returns confirmed blocks starting at a slot |
| [getBlockHeight](./getblockheight.md) | Returns current block height |
| [getBlockTime](./getblocktime.md) | Returns estimated production time of a block |
| [getBlockCommitment](./getblockcommitment.md) | Returns commitment for a block |
| [getBlockProduction](./getblockproduction.md) | Returns recent block production information |
| [getLatestBlockhash](./getlatestblockhash.md) | Returns the latest blockhash |
| [isBlockhashValid](./isblockhashvalid.md) | Checks if a blockhash is still valid |

### Transaction Information

| Method | Description |
|--------|-------------|
| [getTransaction](./gettransaction.md) | Returns transaction details |
| [getTransactionCount](./gettransactioncount.md) | Returns current transaction count |
| [getSignaturesForAddress](./getsignaturesforaddress.md) | Returns signatures for an address |
| [getSignatureStatuses](./getsignaturestatuses.md) | Returns statuses of signatures |
| [getFeeForMessage](./getfeeformessage.md) | Returns fee for a message |

### Token Information

| Method | Description |
|--------|-------------|
| [getTokenAccountBalance](./gettokenaccountbalance.md) | Returns token balance of an account |
| [getTokenAccountsByOwner](./gettokenaccountsbyowner.md) | Returns all token accounts by owner |
| [getTokenAccountsByDelegate](./gettokenaccountsbydelegate.md) | Returns token accounts by delegate |
| [getTokenLargestAccounts](./gettokenlargestaccounts.md) | Returns largest accounts for a token |
| [getTokenSupply](./gettokensupply.md) | Returns total supply of a token |

### Slot Information

| Method | Description |
|--------|-------------|
| [getSlot](./getslot.md) | Returns current slot |
| [getSlotLeader](./getslotleader.md) | Returns current slot leader |
| [getSlotLeaders](./getslotleaders.md) | Returns slot leaders for a range |
| [minimumLedgerSlot](./minimumledgerslot.md) | Returns lowest slot with ledger data |
| [getMaxRetransmitSlot](./getmaxretransmitslot.md) | Returns max slot from retransmit stage |

### Transaction Submission

| Method | Description |
|--------|-------------|
| [sendTransaction](./sendtransaction.md) | Submits a signed transaction |
| [getPriorityFeeEstimate](./getpriorityfeeestimate.md) | Get recommended priority fees (Helius-exclusive) |

---

## WebSocket Methods

See [WebSocket Methods Overview](./websocket-methods.md) for connection details and best practices.

### Account Subscriptions

| Method | Description |
|--------|-------------|
| [accountSubscribe](./websocket/accountsubscribe.md) | Subscribe to account changes |
| [accountUnsubscribe](./websocket/accountunsubscribe.md) | Unsubscribe from account changes |

### Block Subscriptions

| Method | Description |
|--------|-------------|
| [blockSubscribe](./websocket/blocksubscribe.md) | Subscribe to new blocks |
| [blockUnsubscribe](./websocket/blockunsubscribe.md) | Unsubscribe from blocks |

### Log Subscriptions

| Method | Description |
|--------|-------------|
| [logsSubscribe](./websocket/logssubscribe.md) | Subscribe to transaction logs |
| [logsUnsubscribe](./websocket/logsunsubscribe.md) | Unsubscribe from logs |

### Program Subscriptions

| Method | Description |
|--------|-------------|
| [programSubscribe](./websocket/programsubscribe.md) | Subscribe to program account changes |
| [programUnsubscribe](./websocket/programunsubscribe.md) | Unsubscribe from program changes |

### Root Subscriptions

| Method | Description |
|--------|-------------|
| [rootSubscribe](./websocket/rootsubscribe.md) | Subscribe to new roots |
| [rootUnsubscribe](./websocket/rootunsubscribe.md) | Unsubscribe from roots |

### Signature Subscriptions

| Method | Description |
|--------|-------------|
| [signatureSubscribe](./websocket/signaturesubscribe.md) | Subscribe to transaction confirmation |
| [signatureUnsubscribe](./websocket/signatureunsubscribe.md) | Unsubscribe from signature |

### Slot Subscriptions

| Method | Description |
|--------|-------------|
| [slotSubscribe](./websocket/slotsubscribe.md) | Subscribe to slot updates |
| [slotUnsubscribe](./websocket/slotunsubscribe.md) | Unsubscribe from slots |
| [slotsUpdatesSubscribe](./websocket/slotsupdatessubscribe.md) | Subscribe to detailed slot updates |
| [slotsUpdatesUnsubscribe](./websocket/slotsupdatesunsubscribe.md) | Unsubscribe from slot updates |

### Vote Subscriptions

| Method | Description |
|--------|-------------|
| [voteSubscribe](./websocket/votesubscribe.md) | Subscribe to validator votes |
| [voteUnsubscribe](./websocket/voteunsubscribe.md) | Unsubscribe from votes |

---

## Error Codes

| Code | Description |
|------|-------------|
| 400 | Bad Request - Invalid parameters |
| 401 | Unauthorized - Invalid API key |
| 429 | Rate limit exceeded |
| 500 | Internal Server Error |
| 503 | Service Unavailable |
| 504 | Gateway Timeout |

## Rate Limits

| Plan | Price | RPC Requests | DAS & Enhanced APIs |
|------|-------|--------------|---------------------|
| Free | $0/mo | 10 req/s | 2 req/s |
| Developer | $49/mo | 50 req/s | 10 req/s |
| Business | $499/mo | 200 req/s | 50 req/s |
| Professional | $999/mo | 500 req/s | 100 req/s |

### WebSocket Limits

| Resource | Free | Developer | Business | Professional |
|----------|------|-----------|----------|--------------|
| WebSocket Connections | 5 | 150 | 250 | 250 |
| Enhanced WebSockets | — | — | ✓ | ✓ |

## Resources

- [Helius Dashboard](https://dashboard.helius.dev)
- [Helius Documentation](https://www.helius.dev/docs)
- [API Reference](https://www.helius.dev/docs/api-reference)
- [Discord Community](https://discord.com/invite/6GXdee3gBj)
