import { useRef, useState } from 'react'
import { Link, Navigate, useLocation, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { CreditCard, LockKeyhole, Minus, Plus, Trash2 } from 'lucide-react'
import { api, message, useResource, useShop } from './state'
import { OrderBadge, OrderConversation, OrderItems, OrderTracking, orderRefreshMs } from './order'
import { Brand, Empty, ErrorBox, Field, Loading, money, ProductImage, statusText } from './ui'

const mobileError = 'Enter a 10-digit Indian mobile number starting with 6, 7, 8, or 9.'

function MobileField({ saved = '' }) {
  const national = saved.trim().replace(/^\+91[ -]?/, '')
  return <Field label="Mobile number">
    <input name="phone" type="tel" inputMode="numeric" autoComplete="tel-national" required
      maxLength={10} pattern="[6-9][0-9]{9}" placeholder="10-digit mobile number"
      defaultValue={/^[6-9][0-9]{9}$/.test(national) ? national : ''}
      onInvalid={event => event.currentTarget.setCustomValidity(mobileError)}
      onInput={event => {
        const input = event.currentTarget
        input.value = input.value.replace(/[^0-9]/g, '').slice(0, 10)
        input.setCustomValidity('')
      }} />
  </Field>
}

export function Account({ admin = false, register = false }) {
  const { user, ready, authenticate, notify, updateCart } = useShop()
  const { state } = useLocation()
  const navigate = useNavigate()
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const signingIn = useRef(false)
  if (!ready) return <Loading />
  if (user && !signingIn.current && (!admin || user.role === 'ADMIN')) {
    return <Navigate to={admin ? '/admin' : state?.back || '/orders'} replace />
  }
  async function submit(event) {
    event.preventDefault()
    signingIn.current = true
    setError('')
    setBusy(true)
    try {
      const values = Object.fromEntries(new FormData(event.currentTarget))
      await authenticate(register ? 'register' : 'login', { ...values, admin_only: admin })
      if (state?.item) {
        try {
          await updateCart('post', '', state.item)
          notify('Added to your bag.')
        } catch (error) { notify(message(error)) }
      }
      navigate(admin ? '/admin' : state?.back || '/orders', { replace: true })
    } catch (error) { setError(message(error)) }
    finally { signingIn.current = false; setBusy(false) }
  }
  return <section className="account page">
    {admin && <Brand />}
    <div className="panel"><p className="eyebrow">{admin ? 'STORE MANAGEMENT' : 'YOUR TRINETHRA ACCOUNT'}</p>
      <h1>{admin ? 'Admin sign in' : register ? 'Create an account' : 'Welcome back'}</h1>
      <form className="form-grid" onSubmit={submit}>
        {register && <Field label="Full name" name="name" required maxLength={100} autoComplete="name" />}
        <Field label="Email" name="email" type="email" required maxLength={254} autoComplete="email" />
        {register && <MobileField />}
        <Field label="Password" name="password" type="password" required minLength={register ? 8 : 1} maxLength={72} autoComplete={register ? 'new-password' : 'current-password'} />
        {register && <Field label="Confirm password" name="confirm_password" type="password" required minLength={8} maxLength={72} autoComplete="new-password" />}
        <ErrorBox error={error} />
        <button className="button primary" disabled={busy}>{busy ? 'Please wait…' : register ? 'Create account' : 'Sign in'}</button>
      </form>
      {!admin && <p>{register ? 'Already have an account?' : 'New to Trinethra?'} <Link className="text-link" state={state} to={register ? '/login' : '/register'}>{register ? 'Sign in' : 'Create an account'}</Link></p>}
      {admin && <Link className="text-link" to="/">Back to the store</Link>}
    </div>
  </section>
}

const total = items => items.reduce((sum, item) => sum + Number(item.price) * item.quantity, 0)

const orderSummaryTitles = { SHIPPED: 'Package contents', DELIVERED: 'Items delivered', CANCELLED: 'Cancelled items' }
const orderAddressTitles = { SHIPPED: 'Shipping to', DELIVERED: 'Delivered to', CANCELLED: 'Address on order' }

function Summary({ items, delivery, children, orderStatus }) {
  const title = orderSummaryTitles[orderStatus] || 'Order summary'
  return <aside className="panel summary"><h2>{title}</h2>
    {orderStatus ? <OrderItems items={items} /> : items.map((item, index) => <div className="summary-row" key={item.id || index}><span>{item.name || item.product_name} <small>× {item.quantity}</small></span><strong>{money(Number(item.price) * item.quantity)}</strong></div>)}
    <div className="summary-row"><span>Subtotal</span><strong>{money(total(items))}</strong></div>
    {delivery !== undefined && <div className="summary-row"><span>Delivery</span><strong>{Number(delivery) ? money(delivery) : 'Free'}</strong></div>}
    <div className="summary-row summary-total"><span>{orderStatus ? 'Order total' : delivery === undefined ? 'Bag total' : 'Total to pay'}</span><strong>{money(total(items) + Number(delivery || 0))}</strong></div>
    {children}
  </aside>
}

export function Bag() {
  const { ready, user, cart, cartReady, cartError, refreshCart, updateCart } = useShop()
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  async function change(method, id, quantity) {
    setBusy(true)
    setError('')
    try { await updateCart(method, '/' + id, quantity ? { quantity } : undefined) }
    catch (error) { setError(message(error)) }
    finally { setBusy(false) }
  }
  if (!ready) return <Loading />
  return <section className="wrap page"><h1>Shopping bag</h1>
    {cartError ? <ErrorBox error={cartError} retry={refreshCart} />
      : !cartReady ? <Loading />
      : !user ? <Empty title="Sign in to see your bag" link="/login" action="Sign in" />
      : !cart.length ? <Empty title="Your bag is empty" description="Browse the collection to find your next outfit." link="/shop" action="Shop the collection" />
      : <div className="checkout-grid"><div className="bag-list">
        <ErrorBox error={error} />
        {cart.map(item => <article className="panel bag-item" key={item.id}>
          <Link to={'/products/' + item.product_id}><ProductImage src={item.image_url} name={item.name} /></Link>
          <div><h3><Link to={'/products/' + item.product_id}>{item.name}</Link></h3><p>Size {item.size} · {money(item.price)}</p>
            {item.stock < item.quantity && <p className="unavailable">Only {item.stock} available</p>}
            <div className="quantity"><button type="button" aria-label={'Decrease ' + item.name + ' quantity'} disabled={busy || item.quantity <= 1} onClick={() => change('put', item.id, Math.min(item.quantity - 1, Math.max(item.stock, 1)))}><Minus size={15} /></button>
              <span>{item.quantity}</span><button type="button" aria-label={'Increase ' + item.name + ' quantity'} disabled={busy || item.quantity >= Math.min(item.stock, 20)} onClick={() => change('put', item.id, item.quantity + 1)}><Plus size={15} /></button></div>
          </div>
          <button className="icon remove" aria-label={'Remove ' + item.name} disabled={busy} onClick={() => change('delete', item.id)}><Trash2 size={18} /></button>
        </article>)}
      </div><Summary items={cart}>
        {cart.some(item => item.stock < item.quantity) ? <p className="unavailable">Update unavailable items to continue.</p> : <Link className="button primary" to="/checkout">Proceed to checkout</Link>}
        <Link className="text-link" to="/shop">Continue shopping</Link>
      </Summary></div>}
  </section>
}

let razorpayPromise
function loadCheckout() {
  if (window.Razorpay) return Promise.resolve()
  razorpayPromise ||= new Promise((resolve, reject) => {
    const script = document.createElement('script')
    script.src = 'https://checkout.razorpay.com/v1/checkout.js'
    function fail() {
      window.clearTimeout(timer)
      script.remove()
      reject(new Error('Unable to load Razorpay.'))
    }
    const timer = window.setTimeout(fail, 12000)
    script.onload = () => {
      window.clearTimeout(timer)
      if (window.Razorpay) resolve()
      else fail()
    }
    script.onerror = fail
    document.head.appendChild(script)
  }).catch(error => { razorpayPromise = null; throw error })
  return razorpayPromise
}

function openPayment(data, user, name, phone, onResult, onError, onDismiss) {
  const digits = phone.replace(/\D/g, '')
  const contact = /^[6-9][0-9]{9}$/.test(digits) ? '+91' + digits : '+' + digits
  const checkout = new window.Razorpay({
    key: data.key, order_id: data.razorpay_order_id, amount: data.amount, currency: data.currency,
    name: 'TRINETHRA', image: new URL('/logo.webp', window.location.origin).href,
    prefill: { name, email: user.email, contact },
    config: {
      display: {
        sequence: ['upi', 'netbanking'],
        preferences: { show_default_blocks: true },
      },
    },
    theme: { color: '#5b2336' },
    handler: onResult,
    modal: { ondismiss: onDismiss },
  })
  checkout.on('payment.failed', ({ error } = {}) => {
    const description = typeof error?.description === 'string' && error.description.trim()
    const reference = error?.metadata?.payment_id || data.razorpay_order_id
    const detail = description || 'Payment failed. Choose another payment method or try again.'
    onError(`${detail} Payment reference: ${reference}`)
  })
  checkout.open()
}

const addressFields = [
  ['customer_name', 'Full name', 'name', 100], ['phone', 'Mobile number'],
  ['house_number', 'House name or number', 'address-line1', 100], ['street_address', 'Street address', 'address-line2', 250],
  ['landmark', 'Landmark (optional)', '', 120], ['city', 'City', 'address-level2', 100],
  ['district', 'District', '', 100], ['state', 'State', 'address-level1', 100], ['pincode', 'PIN code', 'postal-code', 6],
]

function checkoutKey() {
  const bytes = crypto.getRandomValues(new Uint8Array(16))
  bytes[6] = (bytes[6] & 15) | 64
  bytes[8] = (bytes[8] & 63) | 128
  const hex = Array.from(bytes, byte => byte.toString(16).padStart(2, '0')).join('')
  return [hex.slice(0, 8), hex.slice(8, 12), hex.slice(12, 16), hex.slice(16, 20), hex.slice(20)].join('-')
}

export function Checkout() {
  const { user, cart, cartReady, cartError, refreshCart } = useShop()
  const [params] = useSearchParams()
  const productId = params.get('product')
  const selectedSize = Number(params.get('size'))
  const quantity = Number(params.get('quantity'))
  const { data: product, error: productError, reload: reloadProduct } = useResource(
    productId ? '/products/' + encodeURIComponent(productId) : null, 0, { fresh: true },
  )
  const { data: config, error: configError, reload } = useResource('/health')
  const navigate = useNavigate()
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [verification, setVerification] = useState(null)
  const attempt = useRef(null)
  const size = product?.sizes.find(item => item.id === selectedSize)
  const items = productId ? (size && Number.isInteger(quantity) && quantity > 0 && quantity <= 20
    ? [{ name: product.name, price: product.selling_price, quantity, stock: size.stock }] : []) : cart
  const stockChanged = items.some(item => item.quantity > item.stock)
  const paymentUnavailable = config?.payment_mode === 'unavailable'

  async function verify(result, orderId) {
    setBusy(true)
    setError('')
    setVerification({ result, orderId })
    try {
      await api.post('/payment/verify', result)
      refreshCart()
      navigate('/orders/' + orderId, { replace: true })
    } catch (error) { setError(message(error) + ' Check My orders before paying again.') }
    finally { setBusy(false) }
  }

  async function pay(event) {
    event.preventDefault()
    if (busy || stockChanged || paymentUnavailable) return
    setError('')
    setBusy(true)
    const values = Object.fromEntries(new FormData(event.currentTarget))
    if (productId) values.item = { product_size_id: selectedSize, quantity }
    const serialized = JSON.stringify(values)
    if (attempt.current?.serialized !== serialized || Date.now() > (attempt.current?.expires || Infinity)) {
      attempt.current = { serialized, key: checkoutKey() }
    }
    try {
      await loadCheckout()
      const { data } = await api.post('/payment/create-order', { ...values, checkout_key: attempt.current.key })
      if (data.payment_status === 'PAID' || data.payment_status === 'REVIEW') {
        refreshCart()
        navigate('/orders/' + data.order_id, { replace: true })
        return
      }
      attempt.current.expires = Date.parse(data.expires_at)
      openPayment(data, user, values.customer_name, values.phone, result => verify(result, data.order_id),
        setError, () => { setBusy(false); setError(current => current || 'Payment window closed. You can try again.') })
    } catch (error) {
      if (error.response?.status === 409) {
        if (productId) reloadProduct()
        else refreshCart()
      }
      setError(error.response ? message(error) : 'Unable to load Razorpay. Check your connection and try again.')
      setBusy(false)
    }
  }

  return <section className="wrap page"><h1>Checkout</h1>
    <ErrorBox error={productError || configError || (!productId ? cartError : '')} retry={configError ? reload : productError ? reloadProduct : cartError && !productId ? refreshCart : undefined} />
    {(!config && !configError || productId && !product && !productError || !productId && !cartReady) ? <Loading />
      : !items.length && !productError && !cartError ? <Empty title="No items selected" link="/shop" action="Shop the collection" />
      : items.length > 0 && config && <form className="checkout-grid" onSubmit={pay}>
        <section className="panel"><h2>Delivery address</h2><div className="form-grid two">
          {addressFields.map(([name, label, autoComplete, maxLength]) => name === 'phone'
            ? <MobileField key={name} saved={user.phone || ''} />
            : <Field key={name} label={label} name={name}
              autoComplete={autoComplete || undefined} maxLength={maxLength} required={name !== 'landmark'}
              inputMode={name === 'pincode' ? 'numeric' : undefined}
              pattern={name === 'pincode' ? '[1-9][0-9]{5}' : undefined}
              defaultValue={name === 'customer_name' ? user.name : undefined} />)}
        </div></section>
        <Summary items={items} delivery={config.delivery_charge}>
          <ErrorBox error={error} />
          {stockChanged && <p className="unavailable">Stock has changed. <Link className="text-link" to={productId ? '/products/' + productId : '/bag'}>Update your selection</Link></p>}
          {config.payment_test_mode && <p className="test-payment-note">Test checkout. No money will be charged.</p>}
          {paymentUnavailable && <p className="unavailable" role="status">Online payments are temporarily unavailable. Please try again later.</p>}
          {verification ? <><button type="button" className="button primary" disabled={busy} onClick={() => verify(verification.result, verification.orderId)}>{busy ? 'Verifying…' : 'Check payment again'}</button><Link className="text-link" to={'/orders/' + verification.orderId}>View order</Link></>
            : <button type="submit" className="button primary" disabled={busy || stockChanged || paymentUnavailable}><LockKeyhole size={17} />{busy ? 'Payment in progress…' : 'Pay now'}</button>}
          <p className="summary-note"><CreditCard size={19} /> Online payment powered by Razorpay</p>
        </Summary>
      </form>}
  </section>
}

export function Address({ order }) {
  return <address>{order.customer_name}<br />{order.house_number}, {order.street_address}
    {order.landmark && <><br />{order.landmark}</>}<br />{order.city}, {order.district}, {order.state} {order.pincode}<br />{order.phone}</address>
}

export function History() {
  const { user, logout, notify } = useShop()
  const { data: orders, error, reload } = useResource('/orders/my-orders', orderRefreshMs)
  const navigate = useNavigate()
  async function signOut() {
    try { await logout(); navigate('/') } catch (error) { notify(message(error)) }
  }
  return <section className="wrap page"><div className="section-title"><div><p className="eyebrow">YOUR ACCOUNT</p><h1>My orders</h1></div><button className="button outline" onClick={signOut}>Sign out</button></div>
    <p>Signed in as {user.name}. {user.role === 'ADMIN' && <Link className="text-link" to="/admin">Admin dashboard</Link>}</p>
    <ErrorBox error={error} retry={reload} />
    {!orders && !error && <Loading />}
    {orders?.length === 0 && <Empty title="No orders yet" link="/shop" action="Explore the collection" />}
    <div className="order-list">{orders?.map(order => <Link className="panel order-list-row" to={'/orders/' + order.id} key={order.id}>
      <div className="order-preview">
        {order.items[0] && <ProductImage src={order.items[0].product_image_url} name="" loading="lazy" />}
        <div><h3>{order.items[0]?.product_name || 'Order details'}</h3>
          {order.items.length > 1 && <p>+ {order.items.length - 1} more {order.items.length === 2 ? 'item' : 'items'}</p>}
          <p className="order-reference">{order.reference}</p>
        </div>
      </div>
      <div className="order-preview-status"><strong>{money(order.total_amount)}</strong><OrderBadge status={order.order_status} /></div>
    </Link>)}</div>
  </section>
}

export function OrderPage() {
  const { id } = useParams()
  const { data: order, error, reload } = useResource('/orders/' + id, orderRefreshMs)
  const { user, refreshCart } = useShop()
  const [busy, setBusy] = useState(false)
  const [paymentError, setPaymentError] = useState('')

  function refresh() {
    reload()
    refreshCart()
  }

  async function checkPayment() {
    setBusy(true)
    setPaymentError('')
    try {
      const { data } = await api.post('/payment/orders/' + id + '/resume')
      if (data.payment_status) {
        refresh()
        setBusy(false)
        return
      }
      await loadCheckout()
      openPayment(data, user, order.customer_name, order.phone, async result => {
        try { await api.post('/payment/verify', result) }
        catch (error) { setPaymentError(message(error)) }
        finally { refresh(); setBusy(false) }
      }, setPaymentError, () => { refresh(); setBusy(false) })
    } catch (error) {
      setPaymentError(error.response ? message(error) : error.message)
      setBusy(false)
    }
  }

  return <section className="wrap page"><Link className="text-link" to="/orders">My orders</Link>
    <ErrorBox error={error} retry={reload} />
    {!order && !error && <Loading />}
    {order && <>
      <div className="order-heading">
        <p className="order-reference">{order.reference}</p>
        <h1>{order.items[0]?.product_name || 'Order details'}</h1>
        {order.items.length > 1 && <p>+ {order.items.length - 1} more {order.items.length === 2 ? 'item' : 'items'}</p>}
      </div>
      <div className="order-detail">
        <OrderTracking order={order} />
        <div className="checkout-grid">
          <section className="panel order-address">
            <h2>{orderAddressTitles[order.order_status] || 'Delivery address'}</h2>
            <Address order={order} />
            <p><strong>Payment</strong> {statusText(order.payment_status)}</p>
            <ErrorBox error={paymentError} />
            {['PENDING', 'EXPIRED'].includes(order.payment_status) && <button className="button outline" disabled={busy} onClick={checkPayment}>{busy ? 'Checking…' : order.payment_status === 'PENDING' ? 'Resume payment' : 'Check payment status'}</button>}
            {order.payment_status === 'REVIEW' && <p>Payment was received and availability is being reviewed.</p>}
          </section>
          <Summary items={order.items} delivery={order.delivery_charge} orderStatus={order.order_status}>
            <Link className="button primary" to="/shop">Continue shopping</Link>
          </Summary>
        </div>
        <OrderConversation key={order.id} orderId={order.id} />
      </div>
    </>}
  </section>
}

