import { useState } from 'react'
import Login from './components/Login.jsx'
import Chat from './components/Chat.jsx'

export default function App() {
  const [token, setToken] = useState(() => localStorage.getItem('soc_token') || '')
  const [username, setUsername] = useState(() => localStorage.getItem('soc_user') || '')
  const [isAdmin, setIsAdmin] = useState(() => localStorage.getItem('soc_admin') === '1')

  function onLogin(tok, user, admin) {
    localStorage.setItem('soc_token', tok)
    localStorage.setItem('soc_user', user)
    localStorage.setItem('soc_admin', admin ? '1' : '0')
    setToken(tok)
    setUsername(user)
    setIsAdmin(!!admin)
  }

  function onLogout() {
    localStorage.removeItem('soc_token')
    localStorage.removeItem('soc_user')
    localStorage.removeItem('soc_admin')
    setToken('')
    setUsername('')
    setIsAdmin(false)
  }

  return token
    ? <Chat token={token} username={username} isAdmin={isAdmin} onLogout={onLogout} />
    : <Login onLogin={onLogin} />
}
