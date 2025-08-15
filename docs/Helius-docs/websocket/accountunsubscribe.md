# accountUnsubscribe

Unsubscribe from account change notifications.

## Endpoints

| Network | Endpoint URL |
|---------|--------------|
| **Mainnet** | `wss://mainnet.helius-rpc.com/?api-key=YOUR_API_KEY` |
| **Devnet** | `wss://devnet.helius-rpc.com/?api-key=YOUR_API_KEY` |

## Parameters

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| subscriptionId | number | Yes | Subscription ID to cancel (returned from accountSubscribe) |

## Request Example

```json
{
  "jsonrpc": "2.0",
  "id": 1,
  "method": "accountUnsubscribe",
  "params": [23784]
}
```

## Response

```json
{
  "jsonrpc": "2.0",
  "result": true,
  "id": 1
}
```

### Response Fields

| Field | Type | Description |
|-------|------|-------------|
| result | boolean | `true` if unsubscribe succeeded, `false` otherwise |

## JavaScript Example

```javascript
const ws = new WebSocket('wss://mainnet.helius-rpc.com/?api-key=YOUR_API_KEY');

let subscriptionId = null;

ws.on('message', (data) => {
  const message = JSON.parse(data);
  
  // Store subscription ID when subscribing
  if (message.result && typeof message.result === 'number') {
    subscriptionId = message.result;
  }
});

// Unsubscribe when done
function unsubscribe() {
  if (subscriptionId !== null) {
    ws.send(JSON.stringify({
      jsonrpc: '2.0',
      id: 2,
      method: 'accountUnsubscribe',
      params: [subscriptionId]
    }));
  }
}
```

## Related Methods

- [accountSubscribe](./accountsubscribe.md) - Subscribe to account notifications
