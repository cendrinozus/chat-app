// En production, nginx sert le site et relaie /api vers Flask : chemins relatifs.
const API = import.meta.env.VITE_API_URL ?? ''

export async function login(username, password) {
  const r = await fetch(`${API}/api/login`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ username, password })
  })
  const data = await r.json().catch(() => ({}))
  if (!r.ok) throw new Error(data.error || 'Échec de connexion')
  return data
}

export async function sendMessage(token, message, sessionId) {
  const r = await fetch(`${API}/api/chat`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` },
    body: JSON.stringify({ message, sessionId })
  })
  if (r.status === 401) throw new Error('SESSION_EXPIRED')
  const data = await r.json().catch(() => ({}))
  if (!r.ok) throw new Error(data.error || 'Erreur serveur')
  return data // { output, confirm? } : confirm = blocage d'IP à faire valider
}

export function blockIp(token, action, ip, sessionId) {
  return authed(token, '/api/block', {
    method: 'POST',
    body: JSON.stringify({ action, ip, sessionId })
  })
}

async function authed(token, path, options = {}) {
  const r = await fetch(`${API}${path}`, {
    ...options,
    headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` }
  })
  if (r.status === 401) throw new Error('SESSION_EXPIRED')
  const data = await r.json().catch(() => ({}))
  if (!r.ok) throw new Error(data.error || 'Erreur serveur')
  return data
}

export function changePassword(token, currentPassword, newPassword) {
  return authed(token, '/api/me/password', {
    method: 'POST',
    body: JSON.stringify({ current_password: currentPassword, new_password: newPassword })
  })
}

export function listUsers(token) {
  return authed(token, '/api/users')
}

export function resetUserPassword(token, userId, password) {
  return authed(token, `/api/users/${userId}/password`, {
    method: 'POST',
    body: JSON.stringify({ password })
  })
}

export function deleteUser(token, userId) {
  return authed(token, `/api/users/${userId}`, { method: 'DELETE' })
}

export function createUser(token, username, password, isAdmin) {
  return authed(token, '/api/users', {
    method: 'POST',
    body: JSON.stringify({ username, password, is_admin: isAdmin })
  })
}
