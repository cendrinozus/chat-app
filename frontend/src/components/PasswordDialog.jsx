import { useState } from 'react'
import { changePassword } from '../api.js'

export default function PasswordDialog({ token, onClose, onExpired }) {
  const [current, setCurrent] = useState('')
  const [next, setNext] = useState('')
  const [confirm, setConfirm] = useState('')
  const [err, setErr] = useState('')
  const [ok, setOk] = useState(false)
  const [busy, setBusy] = useState(false)

  async function submit(e) {
    e.preventDefault()
    setErr('')
    if (next !== confirm) { setErr('Les deux mots de passe ne correspondent pas'); return }
    setBusy(true)
    try {
      await changePassword(token, current, next)
      setOk(true)
      setCurrent(''); setNext(''); setConfirm('')
    } catch (ex) {
      if (ex.message === 'SESSION_EXPIRED') { onExpired(); return }
      setErr(ex.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="modal-back" onClick={onClose}>
      <form className="modal" onSubmit={submit} onClick={e => e.stopPropagation()}>
        <h3>Changer mon mot de passe</h3>
        <label>Mot de passe actuel</label>
        <input type="password" value={current} onChange={e => setCurrent(e.target.value)} autoFocus autoComplete="current-password" />
        <label>Nouveau mot de passe</label>
        <input type="password" value={next} onChange={e => setNext(e.target.value)} autoComplete="new-password" />
        <label>Confirmer le nouveau mot de passe</label>
        <input type="password" value={confirm} onChange={e => setConfirm(e.target.value)} autoComplete="new-password" />
        {err && <div className="err">{err}</div>}
        {ok && <div className="ok">Mot de passe modifié.</div>}
        <div className="modal-actions">
          <button type="button" className="ghost" onClick={onClose}>Fermer</button>
          <button className="primary" disabled={busy || !current || !next}>Enregistrer</button>
        </div>
      </form>
    </div>
  )
}
