# blockSubscribe

Subscribe to receive notification anytime a new block is `confirmed` or `finalized`.

> **Warning:** This subscription is considered **unstable** and is only available if the validator was started with the `--rpc-pubsub-enable-block-subscription` flag. The format may change in the future. **Helius does not officially support this method.**

## Endpoints

| Network | Endpoint URL |
|---------|--------------|
| **Mainnet** | `wss://mainnet.helius-rpc.com/?api-key=YOUR_API_KEY` |
| **Devnet** | `wss://devnet.helius-rpc.com/?api-key=YOUR_API_KEY` |

> **Note:** WebSockets have a 10-minute inactivity timer; implementing health checks and sending pings every minute is heavily recommended.

## Parameters

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| filter | string \| object | Yes | Filter criteria for blocks |
| commitment | string | No | Commitment level (finalized, confirmed) |
| encoding | string | No | Encoding format for transaction data |
| transactionDetails | string | No | Level of transaction detail to return |
| maxSupportedTransactionVersion | number | No | Max transaction version to return |
| showRewards | boolean | No | Whether to show rewards in response |

### Filter Options

| Value | Description |
|-------|-------------|
| `all` | Include all transactions in block |
| `{ mentionsAccountOrProgram: pubkey }` | Only transactions mentioning the public key |

## Request Example

```json
{
  "jsonrpc": "2.0",
  "id": "1",
  "method": "blockSubscribe",
  "params": [
    {
      "mentionsAccountOrProgram": "LieKvPRE8XeX3Y2xVNHjKlpAScD12lYySBVQ4HqoJ5op"
    },
    {
      "commitment": "confirmed",
      "encoding": "base64",
      "showRewards": true,
      "transactionDetails": "full"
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

### Notification Format

```json
{
  "jsonrpc": "2.0",
  "method": "blockNotification",
  "params": {
    "result": {
      "context": {
        "slot": 112301554
      },
      "value": {
        "slot": 112301554,
        "block": {
          "previousBlockhash": "...",
          "blockhash": "...",
          "parentSlot": 112301553,
          "transactions": [...],
          "rewards": [...],
          "blockTime": 1639926816,
          "blockHeight": 101210751
        },
        "err": null
      }
    },
    "subscription": 0
  }
}
```

### Notification Fields

| Field | Type | Description |
|-------|------|-------------|
| slot | number | The corresponding slot |
| err | object \| null | Error if something went wrong, otherwise null |
| block | object \| null | A block object as seen in `getBlock` RPC method |

## JavaScript Example

```javascript
const ws = new WebSocket('wss://mainnet.helius-rpc.com/?api-key=YOUR_API_KEY');

ws.on('open', () => {
  ws.send(JSON.stringify({
    jsonrpc: '2.0',
    id: 1,
    method: 'blockSubscribe',
    params: [
      'all',
      {
        commitment: 'confirmed',
        encoding: 'base64',
        transactionDetails: 'signatures',
        showRewards: false
      }
    ]
  }));
});

ws.on('message', (data) => {
  const message = JSON.parse(data);
  if (message.method === 'blockNotification') {
    const { slot, block } = message.params.result.value;
    console.log('New block at slot:', slot);
    console.log('Blockhash:', block?.blockhash);
  }
});
```

## Related Methods

- [blockUnsubscribe](./blockunsubscribe.md) - Unsubscribe from block notifications
