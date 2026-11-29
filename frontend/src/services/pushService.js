const API_BASE_URL = import.meta.env.VITE_API_URL || 'http://localhost:3001'
const PUSH_META_KEY = 'hl_push_subscription'
const PUSH_DEVICE_KEY = 'hl_push_device_id'

export const DEMO_PHONE_NUMBER = '7848043864'

function getOrCreateRelayDeviceId() {
  let existing = localStorage.getItem(PUSH_DEVICE_KEY)
  if (!existing) {
    existing =
      typeof crypto !== 'undefined' && crypto.randomUUID
        ? crypto.randomUUID()
        : `${Date.now()}-${Math.random().toString(36).slice(2)}`
    localStorage.setItem(PUSH_DEVICE_KEY, existing)
  }
  return existing
}

function isPushServiceUnavailableError(err) {
  const msg = String(err?.message || '').toLowerCase()
  const name = String(err?.name || '')
  return (
    name === 'AbortError' ||
    name === 'NotSupportedError' ||
    msg.includes('push service not available') ||
    msg.includes('registration failed')
  )
}

export async function showServiceWorkerNotification(payload = {}) {
  if (typeof Notification === 'undefined' || Notification.permission !== 'granted') {
    return false
  }
  const title = payload.title || 'HazardLens Live Alert'
  const options = {
    body: payload.body || 'New live hazard alert dispatched.',
    icon: '/pwa-192x192.png',
    badge: '/pwa-192x192.png',
    tag: payload.tag || payload.alertId || `hazardlens-${Date.now()}`,
    renotify: true,
    requireInteraction: payload.severity === 'critical' || payload.severity === 'high',
    data: {
      url: payload.url || '/dashboard/notifications',
      alertId: payload.alertId || null,
      phone: payload.phone || null,
    },
  }

  try {
    const { registration } = await ensureServiceWorkerRegistered()
    await registration.showNotification(title, options)
    return true
  } catch {
    try {
      new Notification(title, options)
      return true
    } catch {
      return false
    }
  }
}

export function isPushSupported() {
  return (
    typeof window !== 'undefined' &&
    'serviceWorker' in navigator &&
    'PushManager' in window &&
    'Notification' in window
  )
}

export function getNotificationPermission() {
  if (typeof Notification === 'undefined') return 'unsupported'
  return Notification.permission
}

export function getStoredPushMeta() {
  try {
    const raw = localStorage.getItem(PUSH_META_KEY)
    return raw ? JSON.parse(raw) : null
  } catch {
    return null
  }
}

function saveStoredPushMeta(meta) {
  if (!meta) {
    localStorage.removeItem(PUSH_META_KEY)
    return
  }
  localStorage.setItem(PUSH_META_KEY, JSON.stringify(meta))
}

function urlBase64ToUint8Array(base64String) {
  const padding = '='.repeat((4 - (base64String.length % 4)) % 4)
  const base64 = (base64String + padding).replace(/-/g, '+').replace(/_/g, '/')
  const rawData = window.atob(base64)
  const outputArray = new Uint8Array(rawData.length)
  for (let i = 0; i < rawData.length; ++i) {
    outputArray[i] = rawData.charCodeAt(i)
  }
  return outputArray
}

function uint8ArraysEqual(a, b) {
  if (!a || !b || a.byteLength !== b.byteLength) return false
  const viewA = new Uint8Array(a)
  const viewB = new Uint8Array(b)
  for (let i = 0; i < viewA.length; i++) {
    if (viewA[i] !== viewB[i]) return false
  }
  return true
}

/**
 * Double-checks that a Service Worker is registered and active for the app.
 * Uses VitePWA's registration if present, or registers `/push-sw.js` directly as fallback.
 */
export async function ensureServiceWorkerRegistered() {
  if (!('serviceWorker' in navigator)) {
    throw new Error('Service Workers are not supported in this browser.')
  }

  let registration = await navigator.serviceWorker.getRegistration('/')
  if (!registration) {
    const allRegs = await navigator.serviceWorker.getRegistrations()
    registration = allRegs[0] || null
  }

  if (!registration) {
    registration = await navigator.serviceWorker.register('/push-sw.js', { scope: '/' })
  }

  const readyReg = await Promise.race([
    navigator.serviceWorker.ready,
    new Promise((_, reject) =>
      setTimeout(() => reject(new Error('Timed out waiting for Service Worker to become active.')), 8000)
    ),
  ])

  const activeWorker = readyReg.active || readyReg.installing || readyReg.waiting
  return {
    registration: readyReg,
    scope: readyReg.scope,
    state: activeWorker?.state || 'unknown',
    scriptURL: activeWorker?.scriptURL || '/push-sw.js',
  }
}

export async function getServiceWorkerDiagnostics() {
  if (!isPushSupported()) {
    return {
      supported: false,
      permission: getNotificationPermission(),
      swRegistered: false,
      swState: 'unsupported',
      swScriptUrl: null,
      hasBrowserSubscription: false,
      endpoint: null,
    }
  }

  try {
    const reg =
      (await navigator.serviceWorker.getRegistration('/')) ||
      (await navigator.serviceWorker.getRegistrations())[0] ||
      null

    const worker = reg?.active || reg?.waiting || reg?.installing || null
    const browserSub = reg ? await reg.pushManager.getSubscription() : null

    return {
      supported: true,
      permission: Notification.permission,
      swRegistered: Boolean(reg),
      swState: worker?.state || (reg ? 'registered' : 'not-registered'),
      swScriptUrl: worker?.scriptURL || null,
      swScope: reg?.scope || null,
      hasBrowserSubscription: Boolean(browserSub),
      endpoint: browserSub?.endpoint || null,
    }
  } catch {
    return {
      supported: true,
      permission: getNotificationPermission(),
      swRegistered: false,
      swState: 'error',
      swScriptUrl: null,
      hasBrowserSubscription: false,
      endpoint: null,
    }
  }
}

/**
 * Prompts the user for Notification permission (if needed), creates/reuses a
 * PushManager subscription via the active Service Worker, and persists a unique
 * permanent subscription record in the backend database bound to `phone`.
 */
export async function subscribePermanentPush({ phone, token = null }) {
  if (!isPushSupported()) {
    throw new Error('Web Push API / PushManager is not supported in this browser.')
  }

  const cleanPhone = String(phone || '').replace(/\D/g, '')
  if (cleanPhone.length < 10 || cleanPhone.length > 15) {
    throw new Error('Enter a valid 10–15 digit phone number to register push alerts.')
  }

  let permission = Notification.permission
  if (permission === 'default') {
    permission = await Notification.requestPermission()
  }
  if (permission !== 'granted') {
    throw new Error(
      permission === 'denied'
        ? 'Browser notification permission is blocked. Allow notifications in site settings and try again.'
        : 'Browser notification permission was dismissed.'
    )
  }

  const swInfo = await ensureServiceWorkerRegistered()
  const { registration } = swInfo

  // 1. Fetch permanent VAPID public key from backend
  const keyRes = await fetch(`${API_BASE_URL}/api/push/vapid-public-key`)
  const keyData = await keyRes.json().catch(() => ({}))
  if (!keyRes.ok || !keyData.publicKey) {
    throw new Error(keyData.error || 'Failed to fetch VAPID public key from backend.')
  }

  const applicationServerKey = urlBase64ToUint8Array(keyData.publicKey)

  // 2. Try native PushManager subscription; if browser lacks FCM push service, use SW Socket Relay
  let deliveryMode = 'web-push'
  let subscriptionPayload = null

  let pushSubscription = await registration.pushManager.getSubscription()
  if (pushSubscription) {
    const existingKey = pushSubscription.options?.applicationServerKey
    if (existingKey && !uint8ArraysEqual(existingKey, applicationServerKey.buffer)) {
      await pushSubscription.unsubscribe()
      pushSubscription = null
    }
  }

  if (!pushSubscription) {
    try {
      pushSubscription = await registration.pushManager.subscribe({
        userVisibleOnly: true,
        applicationServerKey,
      })
    } catch (subErr) {
      if (!isPushServiceUnavailableError(subErr)) {
        throw subErr
      }
      deliveryMode = 'sw-socket-relay'
      const deviceId = getOrCreateRelayDeviceId()
      subscriptionPayload = {
        endpoint: `sw-relay://${deviceId}`,
        expirationTime: null,
        keys: { p256dh: '', auth: '' },
      }
    }
  }

  if (pushSubscription && !subscriptionPayload) {
    subscriptionPayload = pushSubscription.toJSON()
  }

  // 3. Save unique permanent subscription in MongoDB
  const headers = { 'Content-Type': 'application/json' }
  if (token) headers.Authorization = `Bearer ${token}`

  const saveRes = await fetch(`${API_BASE_URL}/api/push/subscribe`, {
    method: 'POST',
    headers,
    body: JSON.stringify({
      phone: cleanPhone,
      deliveryMode,
      subscription: subscriptionPayload,
    }),
  })

  const saveData = await saveRes.json().catch(() => ({}))
  if (!saveRes.ok) {
    throw new Error(saveData.error || 'Failed to save permanent push subscription to database.')
  }

  saveStoredPushMeta(saveData.subscription)
  return {
    ...saveData,
    deliveryMode,
    swInfo,
  }
}

export async function fetchSavedSubscriptions({ phone, token = null } = {}) {
  const params = new URLSearchParams()
  if (phone) params.set('phone', String(phone).replace(/\D/g, ''))
  const headers = {}
  if (token) headers.Authorization = `Bearer ${token}`

  const res = await fetch(`${API_BASE_URL}/api/push/subscriptions?${params.toString()}`, {
    headers,
  })
  const data = await res.json().catch(() => ({}))
  if (!res.ok) {
    throw new Error(data.error || 'Failed to fetch saved push subscriptions.')
  }
  return data.subscriptions || []
}

export async function unsubscribePermanentPush({ endpoint = null, subscriptionId = null, token = null } = {}) {
  let resolvedEndpoint = endpoint
  if ('serviceWorker' in navigator) {
    const reg = await navigator.serviceWorker.getRegistration('/')
    const sub = reg ? await reg.pushManager.getSubscription() : null
    if (sub) {
      resolvedEndpoint = resolvedEndpoint || sub.endpoint
      await sub.unsubscribe()
    }
  }

  const headers = { 'Content-Type': 'application/json' }
  if (token) headers.Authorization = `Bearer ${token}`

  await fetch(`${API_BASE_URL}/api/push/unsubscribe`, {
    method: 'DELETE',
    headers,
    body: JSON.stringify({ endpoint: resolvedEndpoint, subscriptionId }),
  }).catch(() => {})

  saveStoredPushMeta(null)
}

export async function sendDemoPushAlert({
  phone = DEMO_PHONE_NUMBER,
  title,
  body,
  severity = 'critical',
  token = null,
} = {}) {
  const headers = { 'Content-Type': 'application/json' }
  if (token) headers.Authorization = `Bearer ${token}`

  const res = await fetch(`${API_BASE_URL}/api/push/demo/send`, {
    method: 'POST',
    headers,
    body: JSON.stringify({
      phone: String(phone || DEMO_PHONE_NUMBER).replace(/\D/g, ''),
      title,
      body,
      severity,
    }),
  })
  const data = await res.json().catch(() => ({}))
  if (!res.ok) {
    throw new Error(data.error || 'Failed to dispatch demo Web Push alert.')
  }
  return data
}
