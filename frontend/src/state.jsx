import axios from 'axios'
import { createContext, useContext, useEffect, useState } from 'react'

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
  const refreshCart = () => api.get('/cart').then(({ data }) => {
    setCart(data)
    setCartError('')
  })

  function accept(data) {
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
      api.get('/cart').then(({ data }) => { if (active) setCart(data) })
        .catch(error => { if (active) setCartError(message(error)) })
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
    setUser(null)
  }

  async function updateCart(method, suffix = '', data) {
    const response = await api.request({ method, url: '/cart' + suffix, data })
    setCart(response.data)
  }

  return <State.Provider value={{ user, ready, cart, cartReady, cartError, notify, authenticate, logout, refreshCart, updateCart }}>
    {children}
    {notice && <div className="toast" role="status">{notice}<button type="button" aria-label="Dismiss notification" onClick={() => notify('')}>×</button></div>}
  </State.Provider>
}

export function useResource(url, refreshMs = 0) {
  const [state, setState] = useState({ url: null, data: null, error: '' })
  const [version, setVersion] = useState(0)
  useEffect(() => {
    if (!url) return
    const controller = new AbortController()
    let timer
    async function refresh() {
      try {
        const { data } = await api.get(url, { signal: controller.signal })
        if (!controller.signal.aborted) setState({ url, data, error: '' })
      } catch (error) {
        if (controller.signal.aborted) return
        const transient = !error.response || error.response.status >= 500
        setState(previous => ({
          url, data: refreshMs && transient && previous.url === url ? previous.data : null, error: message(error),
        }))
      } finally {
        if (refreshMs && !controller.signal.aborted) timer = window.setTimeout(refresh, refreshMs)
      }
    }
    refresh()
    return () => { controller.abort(); window.clearTimeout(timer) }
  }, [url, version, refreshMs])
  return { ...(state.url === url ? state : { data: null, error: '' }), reload: () => setVersion(value => value + 1) }
}

