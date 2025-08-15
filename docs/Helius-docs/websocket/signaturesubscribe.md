# signatureSubscribe

Subscribe to receive a notification when the transaction with the given signature reaches the specified commitment level.

> **Note:** This is a subscription to a single notification. It is automatically cancelled by the server once the notification is sent.

## Endpoints

| Network | Endpoint URL |
|---------|--------------|
| **Mainnet** | `wss://mainnet.helius-rpc.com/?api-key=YOUR_API_KEY` |
| **Devnet** | `wss://devnet.helius-rpc.com/?api-key=YOUR_API_KEY` |

> **Note:** WebSockets have a 10-minute inactivity timer; implementing health checks and sending pings every minute is heavily recommended.

## Parameters

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| signature | string | Yes | Transaction signature, as base-58 encoded string |
| commitment | string | No | Commitment level (finalized, confirmed, processed) |
| enableReceivedNotification | boolean | No | Whether to send notification when signature is received |

> **Note:** The transaction signature must be the first signature from the transaction.

## Request Example

```json
{
  "jsonrpc": "2.0",
  "id": 1,
  "method": "signatureSubscribe",
  "params": [
    "2EBVM6cB8vAAD93Ktr6Vd8p67XPbQzCJX47MpReuiCXJAtcjaxpvWpcg9Ege1Nr5Tk3a2GFrByT7WPBjdsTycY9b",
    {
      "commitment": "finalized",
      "enableReceivedNotification": false
    }
  ]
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

The `result` value is the subscription ID.

### Notification (Processed Transaction)

When the transaction is processed:

```json
{
  "jsonrpc": "2.0",
  "method": "signatureNotification",
  "params": {
    "result": {
      "context": {
        "slot": 5207624
      },
      "value": {
        "err": null
      }
    },
    "subscription": 0
  }
}
```

### Notification (Received Transaction)

When `enableReceivedNotification` is `true` and the signature is received:

```json
{
  "jsonrpc": "2.0",
  "method": "signatureNotification",
  "params": {
    "result": {
      "context": {
        "slot": 5207624
      },
      "value": "receivedSignature"
    },
    "subscription": 0
  }
}
```

### Notification Fields

| Field | Type | Description |
|-------|------|-------------|
| slot | number | The corresponding slot |
| value | object \| string | Result value |
| value.err | object \| null | null if succeeded, TransactionError if failed |

## JavaScript Example

```javascript
const ws = new WebSocket('wss://mainnet.helius-rpc.com/?api-key=YOUR_API_KEY');

const txSignature = '2EBVM6cB8vAAD93Ktr6Vd8p67XPbQzCJX47MpReuiCXJAtcjaxpvWpcg9Ege1Nr5Tk3a2GFrByT7WPBjdsTycY9b';

ws.on('open', () => {
  ws.send(JSON.stringify({
    jsonrpc: '2.0',
    id: 1,
    method: 'signatureSubscribe',
    params: [
      txSignature,
      {
        commitment: 'finalized',
        enableReceivedNotification: true
      }
    ]
  }));
});

ws.on('message', (data) => {
  const message = JSON.parse(data);
  
  if (message.method === 'signatureNotification') {
    const { value } = message.params.result;
    
    if (value === 'receivedSignature') {
      console.log('Transaction received by cluster');
    } else if (value.err === null) {
      console.log('Transaction confirmed successfully!');
    } else {
      console.log('Transaction failed:', value.err);
    }
  }
});
```

## Use Cases

- **Transaction Confirmation**: Wait for a transaction to be confirmed before proceeding
- **User Feedback**: Show real-time transaction status to users
- **Error Handling**: Detect and handle failed transactions

## Related Methods

- [signatureUnsubscribe](./signatureunsubscribe.md) - Unsubscribe from signature notifications
