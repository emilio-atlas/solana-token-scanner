# logsSubscribe

Subscribe to transaction logging.

## Endpoints

| Network | Endpoint URL |
|---------|--------------|
| **Mainnet** | `wss://mainnet.helius-rpc.com/?api-key=YOUR_API_KEY` |
| **Devnet** | `wss://devnet.helius-rpc.com/?api-key=YOUR_API_KEY` |

> **Note:** WebSockets have a 10-minute inactivity timer; implementing health checks and sending pings every minute is heavily recommended.

## Parameters

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| filter | string \| object | Yes | Filter criteria for logs |
| commitment | string | No | Commitment level (finalized, confirmed, processed) |

### Filter Options

| Value | Description |
|-------|-------------|
| `all` | Subscribe to all transactions except simple vote transactions |
| `allWithVotes` | Subscribe to all transactions, including simple vote transactions |
| `{ mentions: [pubkey] }` | Subscribe only to transactions mentioning this address |

> **Note:** The `mentions` field currently only supports one Pubkey string per method call. Listing additional addresses will result in an error.

## Request Example

### Filter by Address

```json
{
  "jsonrpc": "2.0",
  "id": 1,
  "method": "logsSubscribe",
  "params": [
    {
      "mentions": ["11111111111111111111111111111111"]
    },
    {
      "commitment": "finalized"
    }
  ]
}
```

### All Transactions

```json
{
  "jsonrpc": "2.0",
  "id": 1,
  "method": "logsSubscribe",
  "params": [
    "all",
    {
      "commitment": "finalized"
    }
  ]
}
```

## Response

### Subscription Confirmation

```json
{
  "jsonrpc": "2.0",
  "result": 24040,
  "id": 1
}
```

The `result` value is the subscription ID needed to unsubscribe.

### Notification Format

```json
{
  "jsonrpc": "2.0",
  "method": "logsNotification",
  "params": {
    "result": {
      "context": {
        "slot": 5208469
      },
      "value": {
        "signature": "5h6xBEauJ3PK6SWCZ1PGjBvj8vDdWG3KpwATGy1ARAXFSDwt8GFXM7W5Ncn16wmqokgpiKRLuS83KUxyZyv2sUYv",
        "err": null,
        "logs": [
          "Program 11111111111111111111111111111111 invoke [1]",
          "Program 11111111111111111111111111111111 success"
        ]
      }
    },
    "subscription": 24040
  }
}
```

### Notification Fields

| Field | Type | Description |
|-------|------|-------------|
| signature | string | The transaction signature base58 encoded |
| err | object \| null | Error if transaction failed, null if succeeded |
| logs | array[string] | Array of log messages output during execution |

## JavaScript Example

```javascript
const ws = new WebSocket('wss://mainnet.helius-rpc.com/?api-key=YOUR_API_KEY');

ws.on('open', () => {
  // Subscribe to logs mentioning a specific program
  ws.send(JSON.stringify({
    jsonrpc: '2.0',
    id: 1,
    method: 'logsSubscribe',
    params: [
      { mentions: ['TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA'] },
      { commitment: 'finalized' }
    ]
  }));
});

ws.on('message', (data) => {
  const message = JSON.parse(data);
  if (message.method === 'logsNotification') {
    const { signature, logs, err } = message.params.result.value;
    console.log('Transaction:', signature);
    console.log('Logs:', logs);
    if (err) console.log('Error:', err);
  }
});
```

## Related Methods

- [logsUnsubscribe](./logsunsubscribe.md) - Unsubscribe from transaction logging
