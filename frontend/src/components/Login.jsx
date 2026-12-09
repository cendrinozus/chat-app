import { useState } from 'react'
import { login } from '../api.js'

export default function Login({ onLogin }) {
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [err, setErr] = useState('')
  const [loading, setLoading] = useState(false)

  async function submit(e) {
    e.preventDefault()
    setErr('')
    setLoading(true)
    try {
      const data = await login(username, password)
      onLogin(data.token, data.username, data.is_admin)
    } catch (ex) {
      setErr(ex.message)
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="auth-wrap">
      <form className="auth-card" onSubmit={submit}>
        <div className="brand"><span className="dot" /> CIPRES SOC</div>
        <p className="sub">Assistant d'analyse des alertes</p>
        <label>Identifiant</label>
        <input value={username} onChange={e => setUsername(e.target.value)} autoFocus autoComplete="username" />
        <label>Mot de passe</label>
        <input type="password" value={password} onChange={e => setPassword(e.target.value)} autoComplete="current-password" />
        {err && <div className="err">{err}</div>}
        <button disabled={loading}>{loading ? 'Connexion…' : 'Se connecter'}</button>
      </form>
    </div>
  )
}
