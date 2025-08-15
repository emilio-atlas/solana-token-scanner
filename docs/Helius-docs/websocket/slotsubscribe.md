# slotSubscribe

Subscribe to receive notification anytime a slot is processed by the validator.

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
  "method": "slotSubscribe"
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
  "method": "slotNotification",
  "params": {
    "result": {
      "parent": 75,
      "root": 44,
      "slot": 76
    },
    "subscription": 0
  }
}
```

### Notification Fields

| Field | Type | Description |
|-------|------|-------------|
| parent | number | The parent slot |
| root | number | The current root slot |
| slot | number | The newly set slot value |

## JavaScript Example

```javascript
const ws = new WebSocket('wss://mainnet.helius-rpc.com/?api-key=YOUR_API_KEY');

ws.on('open', () => {
  ws.send(JSON.stringify({
    jsonrpc: '2.0',
    id: 1,
    method: 'slotSubscribe'
  }));
});

ws.on('message', (data) => {
  const message = JSON.parse(data);
  if (message.method === 'slotNotification') {
    const { slot, parent, root } = message.params.result;
    console.log(`Slot: ${slot}, Parent: ${parent}, Root: ${root}`);
  }
});
```

## Use Cases

- **Network Monitoring**: Track slot progression in real-time
- **Synchronization**: Keep applications in sync with network state
- **Performance Metrics**: Measure slot production rate

## Related Methods

- [slotUnsubscribe](./slotunsubscribe.md) - Unsubscribe from slot notifications
- [slotsUpdatesSubscribe](./slotsupdatessubscribe.md) - More detailed slot updates
