# Solana WebSocket Methods

This document provides a comprehensive overview of all available WebSocket methods for Solana RPC.

## Endpoints

WebSockets are available on mainnet and devnet with the following URLs:

| Network | Endpoint URL |
|---------|--------------|
| **Mainnet** | `wss://mainnet.helius-rpc.com/?api-key=YOUR_API_KEY` |
| **Devnet** | `wss://devnet.helius-rpc.com/?api-key=YOUR_API_KEY` |

> **Important:** WebSockets have a 10-minute inactivity timer; implementing health checks and sending pings every minute is heavily recommended to keep the connection alive.

---

## Account Subscriptions

| Method | Description |
|--------|-------------|
| [accountSubscribe](./websocket/accountsubscribe.md) | Subscribe to an account to receive notifications when the lamports or data for a given account public key changes |
| [accountUnsubscribe](./websocket/accountunsubscribe.md) | Unsubscribe from account change notifications |

## Block Subscriptions

| Method | Description |
|--------|-------------|
| [blockSubscribe](./websocket/blocksubscribe.md) | Subscribe to receive notification anytime a new block is confirmed or finalized |
| [blockUnsubscribe](./websocket/blockunsubscribe.md) | Unsubscribe from block notifications |

## Log Subscriptions

| Method | Description |
|--------|-------------|
| [logsSubscribe](./websocket/logssubscribe.md) | Subscribe to transaction logging |
| [logsUnsubscribe](./websocket/logsunsubscribe.md) | Unsubscribe from transaction logging |

## Program Subscriptions

| Method | Description |
|--------|-------------|
| [programSubscribe](./websocket/programsubscribe.md) | Subscribe to a program to receive notifications when the lamports or data for accounts owned by the program changes |
| [programUnsubscribe](./websocket/programunsubscribe.md) | Unsubscribe from program notifications |

## Root Subscriptions

| Method | Description |
|--------|-------------|
| [rootSubscribe](./websocket/rootsubscribe.md) | Subscribe to receive notification anytime a new root is set by the validator |
| [rootUnsubscribe](./websocket/rootunsubscribe.md) | Unsubscribe from root notifications |

## Signature Subscriptions

| Method | Description |
|--------|-------------|
| [signatureSubscribe](./websocket/signaturesubscribe.md) | Subscribe to a transaction signature to receive notification when the transaction is confirmed |
| [signatureUnsubscribe](./websocket/signatureunsubscribe.md) | Unsubscribe from signature confirmation notification |

## Slot Subscriptions

| Method | Description |
|--------|-------------|
| [slotSubscribe](./websocket/slotsubscribe.md) | Subscribe to receive notification anytime a slot is processed by the validator |
| [slotUnsubscribe](./websocket/slotunsubscribe.md) | Unsubscribe from slot notifications |
| [slotsUpdatesSubscribe](./websocket/slotsupdatessubscribe.md) | Subscribe to receive notification anytime a slot is processed, optimized for high performance applications |
| [slotsUpdatesUnsubscribe](./websocket/slotsupdatesunsubscribe.md) | Unsubscribe from slots updates notifications |

## Vote Subscriptions

| Method | Description |
|--------|-------------|
| [voteSubscribe](./websocket/votesubscribe.md) | Subscribe to receive notification anytime a new vote is observed in gossip |
| [voteUnsubscribe](./websocket/voteunsubscribe.md) | Unsubscribe from vote notifications |

---

## Common Parameters

### Commitment Levels

Most WebSocket subscriptions accept a `commitment` parameter:

| Level | Description |
|-------|-------------|
| `processed` | Query the most recent block which has reached 1 confirmation |
| `confirmed` | Query the most recent block which has reached 1 confirmation by supermajority |
| `finalized` | Query the most recent block which has been finalized by supermajority |

### Encoding Options

Account data can be returned in different encodings:

| Encoding | Description |
|----------|-------------|
| `base58` | Slow, legacy encoding |
| `base64` | Standard binary encoding |
| `base64+zstd` | Compressed binary encoding |
| `jsonParsed` | Human-readable JSON (when parser available) |

---

## Connection Best Practices

1. **Implement Health Checks**: Send ping frames every 30-60 seconds to prevent timeout
2. **Handle Reconnection**: Implement automatic reconnection with exponential backoff
3. **Manage Subscriptions**: Keep track of subscription IDs to properly unsubscribe
4. **Error Handling**: Handle WebSocket errors and closed connections gracefully

### Example Connection (JavaScript)

```javascript
const ws = new WebSocket('wss://mainnet.helius-rpc.com/?api-key=YOUR_API_KEY');

// Keep connection alive with pings
const pingInterval = setInterval(() => {
  if (ws.readyState === WebSocket.OPEN) {
    ws.ping();
  }
}, 30000);

ws.on('open', () => {
  console.log('Connected to Helius WebSocket');
  
  // Subscribe to account changes
  ws.send(JSON.stringify({
    jsonrpc: '2.0',
    id: 1,
    method: 'accountSubscribe',
    params: [
      'YOUR_ACCOUNT_ADDRESS',
      { encoding: 'jsonParsed', commitment: 'finalized' }
    ]
  }));
});

ws.on('message', (data) => {
  const message = JSON.parse(data);
  console.log('Received:', message);
});

ws.on('close', () => {
  clearInterval(pingInterval);
  console.log('Connection closed');
});

ws.on('error', (error) => {
  console.error('WebSocket error:', error);
});
```

---

## Resources

- [Endpoints Reference](./endpoints.md)
- [Authentication Guide](./authentication.md)
- [Helius Dashboard](https://dashboard.helius.dev)
