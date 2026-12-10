import { useEffect, useRef, useState } from 'react'
import { sendMessage, blockIp } from '../api.js'
import PasswordDialog from './PasswordDialog.jsx'
import UsersDialog from './UsersDialog.jsx'
import logoCipres from '../assets/logo-cipres.png'

function getSessionId() {
  let s = localStorage.getItem('soc_session')
  if (!s) {
    s = (crypto.randomUUID && crypto.randomUUID()) || String(Date.now())
    localStorage.setItem('soc_session', s)
  }
  return s
}

const ACCUEIL = "Bonjour. Donne une référence d'alerte pour commencer : une IP, un numéro de règle comme rule.id:550, ou /load <référence>. Ensuite, pose tes questions. /bloques affiche les IP bloquées sur la FortiGate. Administrateurs : /bloquer <IP> [fortigate|agent] bloque une IP après confirmation."

export default function Chat({ token, username, isAdmin, onLogout }) {
  const [messages, setMessages] = useState([{ role: 'assistant', text: ACCUEIL }])
  const [input, setInput] = useState('')
  const [busy, setBusy] = useState(false)
  const [dialog, setDialog] = useState(null) // 'password' | 'users' | null
  const [waited, setWaited] = useState(0) // secondes d'attente de la réponse
  const endRef = useRef(null)

  useEffect(() => { endRef.current?.scrollIntoView({ behavior: 'smooth' }) }, [messages, busy])

  useEffect(() => {
    if (!busy) { setWaited(0); return }
    const t = setInterval(() => setWaited(w => w + 1), 1000)
    return () => clearInterval(t)
  }, [busy])

  async function send(e) {
    e?.preventDefault()
    const text = input.trim()
    if (!text || busy) return
    setInput('')
    setMessages(m => [...m, { role: 'user', text }])
    setBusy(true)
    try {
      const data = await sendMessage(token, text, getSessionId())
      setMessages(m => [...m, { role: 'assistant', text: data.output, confirm: data.confirm }])
    } catch (ex) {
      if (ex.message === 'SESSION_EXPIRED') { onLogout(); return }
      setMessages(m => [...m, { role: 'assistant', text: `Erreur : ${ex.message}`, error: true }])
    } finally {
      setBusy(false)
    }
  }

  // Réponse aux boutons Exécuter / Refuser d'une demande de blocage d'IP.
  async function decide(index, approved) {
    const c = messages[index].confirm
    setMessages(m => m.map((x, i) => (i === index ? { ...x, confirm: null, decided: approved ? 'Exécution demandée' : 'Refusé' } : x)))
    if (!approved) {
      setMessages(m => [...m, { role: 'assistant', text: `Blocage de ${c.ip} annulé.` }])
      return
    }
    setBusy(true)
    try {
      const data = await blockIp(token, c.action, c.ip, getSessionId())
      setMessages(m => [...m, { role: 'assistant', text: data.output }])
    } catch (ex) {
      if (ex.message === 'SESSION_EXPIRED') { onLogout(); return }
      setMessages(m => [...m, { role: 'assistant', text: `Erreur : ${ex.message}`, error: true }])
    } finally {
      setBusy(false)
    }
  }

  function newSession() {
    localStorage.removeItem('soc_session')
    setMessages([{ role: 'assistant', text: 'Nouvelle session. Donne une référence d\'alerte.' }])
  }

  return (
    <div className="chat-app">
      <header className="chat-header">
        <div className="title">
          <img src={logoCipres} alt="CIPRES" className="header-logo" />
          <div>
            <div className="name">CIPRES SOC</div>
            <div className="tagline">Analyse d'alertes</div>
          </div>
        </div>
        <div className="actions">
          <button className="ghost" onClick={newSession}>Nouvelle session</button>
          {isAdmin && <button className="ghost" onClick={() => setDialog('users')}>Utilisateurs</button>}
          <button className="ghost" onClick={() => setDialog('password')}>Mot de passe</button>
          <span className="user"><span className="avatar">{username.slice(0, 2).toUpperCase()}</span>{username}</span>
          <button className="ghost" onClick={onLogout}>Déconnexion</button>
        </div>
      </header>

      <main className="messages"><div className="thread">
        {messages.map((m, i) => (
          <div key={i} className={`bubble ${m.role} ${m.error ? 'error' : ''}`}>
            <div className="who">{m.role === 'user' ? username : 'Analyste IA'}</div>
            <div className="txt">{m.text}</div>
            {m.confirm && (
              <div className="confirm">
                <button className="btn-danger" disabled={busy} onClick={() => decide(i, true)}>Exécuter</button>
                <button className="ghost" disabled={busy} onClick={() => decide(i, false)}>Refuser</button>
              </div>
            )}
            {m.decided && <div className="decided">{m.decided}</div>}
          </div>
        ))}
        {busy && (
          <div className="bubble assistant">
            <div className="who">Analyste IA</div>
            <div className="txt typing"><span></span><span></span><span></span></div>
            {waited >= 15 && (
              <div className="waiting">
                Analyse en cours depuis {Math.floor(waited / 60) > 0 ? `${Math.floor(waited / 60)} min ` : ''}{waited % 60} s — cela peut prendre quelques minutes.
              </div>
            )}
          </div>
        )}
        <div ref={endRef} />
      </div></main>

      <form className="composer" onSubmit={send}><div className="composer-inner">
        <input
          value={input}
          onChange={e => setInput(e.target.value)}
          placeholder="Référence (rule.id:550, une IP), question, ou /bloquer <IP>…"
          disabled={busy}
        />
        <button className="btn-primary" disabled={busy || !input.trim()}>Envoyer</button>
      </div></form>

      {dialog === 'password' && <PasswordDialog token={token} onClose={() => setDialog(null)} onExpired={onLogout} />}
      {dialog === 'users' && <UsersDialog token={token} currentUser={username} onClose={() => setDialog(null)} onExpired={onLogout} />}
    </div>
  )
}
