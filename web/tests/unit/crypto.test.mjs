import assert from 'node:assert/strict'
import { webcrypto } from 'node:crypto'
import { after, before, test } from 'node:test'
import {
  arrayBufferToBase64,
  base64ToArrayBuffer,
  decryptAesGcm,
  decryptAesKeyWithRsa,
  encryptAesGcm,
  encryptAesKeyWithRsa,
  exportPublicKeyToSpkiPem,
  generateRsaKeyPair,
  importPublicKeyFromSpkiPem,
} from '../../lib/crypto.ts'

before(() => {
  globalThis.window = { crypto: webcrypto }
})

after(() => {
  delete globalThis.window
})

test('the recipient decrypts a secret using its private key', async () => {
  const plaintext = 'A secret for the recipient: café'
  const recipient = await generateRsaKeyPair()
  const publicKeyPem = await exportPublicKeyToSpkiPem(recipient.publicKey)
  const publicKey = await importPublicKeyFromSpkiPem(publicKeyPem)
  const { ciphertext, iv, rawAesKey } = await encryptAesGcm(plaintext)
  const wrappedKey = await encryptAesKeyWithRsa(rawAesKey, publicKey)

  const unwrappedKey = await decryptAesKeyWithRsa(wrappedKey, recipient.privateKey)
  assert.equal(await decryptAesGcm(ciphertext, iv, unwrappedKey), plaintext)
})

test('a different private key cannot unwrap the AES key', async () => {
  const [recipient, otherDevice] = await Promise.all([generateRsaKeyPair(), generateRsaKeyPair()])
  const { rawAesKey } = await encryptAesGcm('secret')
  const wrappedKey = await encryptAesKeyWithRsa(rawAesKey, recipient.publicKey)

  await assert.rejects(decryptAesKeyWithRsa(wrappedKey, otherDevice.privateKey), {
    name: 'OperationError',
  })
})

for (const field of ['ciphertext', 'iv']) {
  test(`AES-GCM rejects a changed ${field}`, async () => {
    const envelope = await encryptAesGcm('secret')
    const bytes = new Uint8Array(base64ToArrayBuffer(envelope[field]))
    bytes[0] ^= 1
    envelope[field] = arrayBufferToBase64(bytes.buffer)

    await assert.rejects(decryptAesGcm(envelope.ciphertext, envelope.iv, envelope.rawAesKey), {
      name: 'OperationError',
    })
  })
}

test('each encryption generates its own 12-byte IV', async () => {
  const first = await encryptAesGcm('same plaintext')
  const second = await encryptAesGcm('same plaintext')

  assert.equal(base64ToArrayBuffer(first.iv).byteLength, 12)
  assert.equal(base64ToArrayBuffer(second.iv).byteLength, 12)
  assert.notEqual(first.iv, second.iv)
})
