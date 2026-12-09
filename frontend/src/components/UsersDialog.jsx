import { useEffect, useState } from 'react'
import { createUser, deleteUser, listUsers, resetUserPassword } from '../api.js'

export default function UsersDialog({ token, currentUser, onClose, onExpired }) {
  const [users, setUsers] = useState([])
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [isAdmin, setIsAdmin] = useState(false)
  const [err, setErr] = useState('')
  const [ok, setOk] = useState('')
  const [busy, setBusy] = useState(false)
  const [resetId, setResetId] = useState(null)
  const [resetPwd, setResetPwd] = useState('')

  function handle(ex) {
    if (ex.message === 'SESSION_EXPIRED') onExpired()
    else setErr(ex.message)
  }

  function refresh() {
    listUsers(token).then(setUsers).catch(handle)
  }

  useEffect(refresh, [token])

  async function remove(u) {
    if (!window.confirm(`Supprimer le compte « ${u.username} » ?`)) return
    setErr(''); setOk('')
    try {
      await deleteUser(token, u.id)
      setOk(`Compte « ${u.username} » supprimé.`)
      refresh()
    } catch (ex) {
      handle(ex)
    }
  }

  async function submitReset(e, u) {
    e.preventDefault()
    setErr(''); setOk('')
    try {
      await resetUserPassword(token, u.id, resetPwd)
      setOk(`Mot de passe de « ${u.username} » réinitialisé.`)
      setResetId(null); setResetPwd('')
    } catch (ex) {
      handle(ex)
    }
  }

  async function submit(e) {
    e.preventDefault()
    setErr(''); setOk('')
    setBusy(true)
    try {
      await createUser(token, username.trim(), password, isAdmin)
      setOk(`Utilisateur « ${username.trim()} » créé.`)
      setUsername(''); setPassword(''); setIsAdmin(false)
      refresh()
    } catch (ex) {
      handle(ex)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="modal-back" onClick={onClose}>
      <div className="modal wide" onClick={e => e.stopPropagation()}>
        <h3>Utilisateurs</h3>
        <ul className="user-list">
          {users.map(u => (
            <li key={u.id}>
              <div className="user-row">
                <span className="name">
                  {u.username}
                  {u.is_admin && <span className="badge">admin</span>}
                </span>
                {u.username !== currentUser && (
                  <span className="row-actions">
                    <button type="button" className="link" onClick={() => { setResetId(resetId === u.id ? null : u.id); setResetPwd('') }}>
                      Réinitialiser
                    </button>
                    <button type="button" className="link danger" onClick={() => remove(u)}>Supprimer</button>
                  </span>
                )}
              </div>
              {resetId === u.id && (
                <form className="reset-form" onSubmit={e => submitReset(e, u)}>
                  <input type="password" placeholder="Nouveau mot de passe" value={resetPwd}
                    onChange={e => setResetPwd(e.target.value)} autoFocus autoComplete="new-password" />
                  <button className="primary" disabled={!resetPwd}>OK</button>
                </form>
              )}
            </li>
          ))}
        </ul>

        <form onSubmit={submit} className="user-form">
          <h4>Nouvel utilisateur</h4>
          <label>Identifiant</label>
          <input value={username} onChange={e => setUsername(e.target.value)} autoComplete="off" />
          <label>Mot de passe</label>
          <input type="password" value={password} onChange={e => setPassword(e.target.value)} autoComplete="new-password" />
          <label className="check">
            <input type="checkbox" checked={isAdmin} onChange={e => setIsAdmin(e.target.checked)} />
            Administrateur (peut créer des utilisateurs)
          </label>
          {err && <div className="err">{err}</div>}
          {ok && <div className="ok">{ok}</div>}
          <div className="modal-actions">
            <button type="button" className="ghost" onClick={onClose}>Fermer</button>
            <button className="primary" disabled={busy || !username.trim() || !password}>Créer</button>
          </div>
        </form>
      </div>
    </div>
  )
}
