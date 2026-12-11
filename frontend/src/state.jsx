import axios from 'axios'
import { createContext, useContext, useEffect, useRef, useState } from 'react'

let csrf = ''
export const api = axios.create({ baseURL: import.meta.env.VITE_API_URL || '/api', withCredentials: true })
api.interceptors.request.use(config => {
  if (csrf && config.method !== 'get') config.headers['X-CSRF-Token'] = csrf
  return config
})

export function message(error) {
  const detail = error.response?.data?.detail
  if (Array.isArray(detail)) return detail.map(item => item.msg.replace(/^Value error, /, '')).join(' ')
  if (typeof detail === 'string') return detail
  return error.response ? 'Something went wrong. Try again.' : 'Unable to connect. Try again shortly.'
}

const State = createContext(null)
export const useShop = () => useContext(State)

export function ShopProvider({ children }) {
  const [user, setUser] = useState(null)
  const [ready, setReady] = useState(false)
  const [cart, setCart] = useState([])
  const [cartOwner, setCartOwner] = useState(null)
  const [cartError, setCartError] = useState('')
  const [notice, notify] = useState('')
  const cartReady = !user || cartOwner === user.id
  const cartRevision = useRef(0)
  async function refreshCart() {
    const revision = cartRevision.current
    try {
      const { data } = await api.get('/cart')
      if (revision === cartRevision.current) {
        setCart(data)
        setCartError('')
      }
    } catch (error) {
      if (revision === cartRevision.current) setCartError(message(error))
    }
  }

  function accept(data) {
    cartRevision.current += 1
    csrf = data.csrf
    setUser(data.user)
  }

  useEffect(() => {
    api.get('/auth/me').then(({ data }) => accept(data)).catch(() => {}).finally(() => setReady(true))
  }, [])

  useEffect(() => {
    let active = true
    setCartError('')
    if (user) {
      const revision = cartRevision.current
      api.get('/cart').then(({ data }) => { if (active && revision === cartRevision.current) setCart(data) })
        .catch(error => { if (active && revision === cartRevision.current) setCartError(message(error)) })
        .finally(() => { if (active) setCartOwner(user.id) })
    } else {
      setCart([])
      setCartOwner(null)
    }
    return () => { active = false }
  }, [user])

  useEffect(() => {
    if (!notice) return
    const timeout = setTimeout(() => notify(''), 4200)
    return () => clearTimeout(timeout)
  }, [notice])

  async function authenticate(type, values) {
    const { data } = await api.post('/auth/' + type, values)

    accept(data)
    return data.user
  }

  async function logout() {
    await api.post('/auth/logout')
    csrf = ''
    cartRevision.current += 1
    setUser(null)
  }

  async function updateCart(method, suffix = '', data) {
    const response = await api.request({ method, url: '/cart' + suffix, data })
    cartRevision.current += 1
    setCart(response.data)
    setCartError('')
  }

  return <State.Provider value={{ user, ready, cart, cartReady, cartError, notify, authenticate, logout, refreshCart, updateCart }}>
    {children}
    {notice && <div className="toast" role="status">{notice}<button type="button" aria-label="Dismiss notification" onClick={() => notify('')}>×</button></div>}
  </State.Provider>
}

export function useResource(url, refreshMs = 0, { fresh = false } = {}) {
  const [state, setState] = useState({ url: null, data: null, error: '' })
  const [version, setVersion] = useState(0)
  const lastReload = useRef(0)
  useEffect(() => {
    if (!url) return
    const controller = new AbortController()
    let timer
    let running = false
    let bypassCache = fresh || version !== lastReload.current
    lastReload.current = version
    async function refresh() {
      if (running || (refreshMs && document.hidden)) return
      running = true
      window.clearTimeout(timer)
      const catalog = /^\/products(?:[/?]|$)/.test(url)
      const params = bypassCache && catalog ? { fresh: 1 } : undefined
      try {
        const { data } = await api.get(url, { signal: controller.signal, params })
        if (!controller.signal.aborted) setState({ url, data, error: '' })
      } catch (error) {
        if (controller.signal.aborted) return
        const transient = !error.response || error.response.status >= 500
        setState(previous => ({
          url, data: refreshMs && transient && previous.url === url ? previous.data : null, error: message(error),
        }))
      } finally {
        running = false
        bypassCache = fresh
        if (refreshMs && !controller.signal.aborted && !document.hidden) {
          timer = window.setTimeout(refresh, refreshMs)
        }
      }
    }
    if (refreshMs) document.addEventListener('visibilitychange', refresh)
    refresh()
    return () => {
      controller.abort()
      window.clearTimeout(timer)
      if (refreshMs) document.removeEventListener('visibilitychange', refresh)
    }
  }, [url, version, refreshMs, fresh])
  return { ...(state.url === url ? state : { data: null, error: '' }), reload: () => setVersion(value => value + 1) }
}

