# slotsUpdatesSubscribe

Subscribe to receive a notification from the validator on a variety of updates on every slot.

This method provides more detailed slot updates compared to `slotSubscribe`, making it optimized for high-performance applications.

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
  "method": "slotsUpdatesSubscribe"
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
  "method": "slotsUpdatesNotification",
  "params": {
    "result": {
      "parent": 75,
      "slot": 76,
      "timestamp": 1625081266243,
      "type": "firstShredReceived"
    },
    "subscription": 0
  }
}
```

### Notification Fields

| Field | Type | Description |
|-------|------|-------------|
| parent | number | The parent slot |
| slot | number | The newly updated slot |
| timestamp | number | Unix timestamp of the update |
| type | string | The type of update |

### Update Types

| Type | Description |
|------|-------------|
| `firstShredReceived` | First shred of the slot was received |
| `completed` | Slot was completed |
| `createdBank` | Bank was created |
| `frozen` | Bank was frozen |
| `dead` | Slot was marked dead |
| `optimisticConfirmation` | Slot reached optimistic confirmation |
| `root` | Slot was rooted |

## JavaScript Example

```javascript
const ws = new WebSocket('wss://mainnet.helius-rpc.com/?api-key=YOUR_API_KEY');

ws.on('open', () => {
  ws.send(JSON.stringify({
    jsonrpc: '2.0',
    id: 1,
    method: 'slotsUpdatesSubscribe'
  }));
});

ws.on('message', (data) => {
  const message = JSON.parse(data);
  if (message.method === 'slotsUpdatesNotification') {
    const { slot, type, timestamp } = message.params.result;
    console.log(`Slot ${slot}: ${type} at ${new Date(timestamp).toISOString()}`);
  }
});
```

## Use Cases

- **Performance Monitoring**: Track slot processing times
- **Network Analysis**: Monitor slot lifecycle stages
- **High-Frequency Trading**: Get earliest notification of new slots

## Related Methods

- [slotsUpdatesUnsubscribe](./slotsupdatesunsubscribe.md) - Unsubscribe from slots updates
- [slotSubscribe](./slotsubscribe.md) - Simpler slot notifications
