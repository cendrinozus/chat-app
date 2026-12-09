import { useState } from 'react'
import { login } from '../api.js'
import logoCipres from '../assets/logo-cipres.png'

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
      <div className="auth-stripe" />
      <div className="auth-box">
        <div className="auth-head">
          <img src={logoCipres} alt="CIPRES" className="auth-logo" />
          <h1>CIPRES SOC</h1>
          <p>Assistant d'analyse des alertes</p>
        </div>

        <div className="auth-card">
          <div className="card-band">Connexion</div>
          <form onSubmit={submit} className="card-body">
            <label>Identifiant</label>
            <input className="input" value={username} onChange={e => setUsername(e.target.value)} autoFocus autoComplete="username" />
            <label>Mot de passe</label>
            <input className="input" type="password" placeholder="••••••••" value={password} onChange={e => setPassword(e.target.value)} autoComplete="current-password" />
            {err && <div className="err">{err}</div>}
            <button className="btn-primary block" disabled={loading}>{loading ? 'Connexion en cours…' : 'Se connecter'}</button>
          </form>
        </div>
      </div>
    </div>
  )
}
