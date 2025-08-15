# rootSubscribe

Subscribe to receive notification anytime a new root is set by the validator.

## Endpoints

| Network | Endpoint URL |
|---------|--------------|
| **Mainnet** | `wss://mainnet.helius-rpc.com/?api-key=YOUR_API_KEY` |
| **Devnet** | `wss://devnet.helius-rpc.com/?api-key=YOUR_API_KEY` |

> **Note:** WebSockets have a 10-minute inactivity timer; implementing health checks and sending pings every minute is heavily recommended.

## Parameters

No parameters required.

## Request Example

```json
{
  "jsonrpc": "2.0",
  "id": 1,
  "method": "rootSubscribe"
}
```

## Response

### Subscription Confirmation

```json
{
  "jsonrpc": "2.0",
  "result": 0,
  "id": 1
}
```

The `result` value is the subscription ID needed to unsubscribe.

### Notification Format

```json
{
  "jsonrpc": "2.0",
  "method": "rootNotification",
  "params": {
    "result": 42,
    "subscription": 0
  }
}
```

### Notification Fields

| Field | Type | Description |
|-------|------|-------------|
| result | number | The new root slot |

## JavaScript Example

```javascript
const ws = new WebSocket('wss://mainnet.helius-rpc.com/?api-key=YOUR_API_KEY');

ws.on('open', () => {
  ws.send(JSON.stringify({
    jsonrpc: '2.0',
    id: 1,
    method: 'rootSubscribe'
  }));
});

ws.on('message', (data) => {
  const message = JSON.parse(data);
  if (message.method === 'rootNotification') {
    const rootSlot = message.params.result;
    console.log('New root slot:', rootSlot);
  }
});
```

## Use Cases

- **Finality Tracking**: Monitor when blocks become finalized
- **Consensus Monitoring**: Track validator consensus progress

## Related Methods

- [rootUnsubscribe](./rootunsubscribe.md) - Unsubscribe from root notifications
