import { useState } from 'react'
import { Check, ClipboardCheck, Clock3, Package, PackageCheck, Truck, XCircle } from 'lucide-react'

import { api, message, useResource } from './state'
import { ErrorBox, Field, Loading, money, ProductImage, statusText } from './ui'

export const orderRefreshMs = 15000

const dateLabel = new Intl.DateTimeFormat('en-IN', { day: 'numeric', month: 'short', timeZone: 'UTC' })
const timeLabel = new Intl.DateTimeFormat('en-IN', {
  day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit', timeZone: 'Asia/Kolkata',
})

export function OrderBadge({ status }) {
  return <span className={'order-badge badge-' + status.toLowerCase()}>{statusText(status)}</span>
}

const deliverySteps = [
  {
    status: 'PLACED', label: 'Order placed', icon: ClipboardCheck,
    title: 'Order confirmed', detail: 'We’ve received your order.',
  },
  {
    status: 'PROCESSING', label: 'Processing', icon: Package,
    title: 'Preparing your order', detail: 'Your items are being packed for dispatch.',
  },
  {
    status: 'SHIPPED', label: 'Shipping', icon: Truck,
    title: 'Your order is on its way', detail: 'Your package is on its way to the delivery address.',
  },
  {
    status: 'DELIVERED', label: 'Delivered', icon: PackageCheck,
    title: 'Delivery successful', detail: 'Your order has arrived. Thank you for shopping with TRINETHRA.',
  },
]

const waiting = {
  title: 'Awaiting payment', detail: 'Your order will be confirmed after payment.', icon: Clock3,
}

export function OrderTracking({ order }) {
  const status = order.order_status
  const current = deliverySteps.findIndex(step => step.status === status)
  const delivered = status === 'DELIVERED'
  const cancelled = status === 'CANCELLED'
  const view = cancelled ? {
    title: 'Order cancelled',
    detail: order.payment_status === 'EXPIRED' ? 'The checkout time expired before payment.' : 'This order will not be delivered.',
    icon: XCircle,
  } : deliverySteps[current] || waiting
  const StateIcon = view.icon
  const estimate = order.estimated_delivery
  const updatedAt = order.status_updated_at

  return <section className={'panel order-tracking tracking-' + status.toLowerCase()} aria-label="Order tracking">
    <div className="tracking-state" aria-live="polite">
      <span className="tracking-state-icon"><StateIcon size={25} aria-hidden="true" /></span>
      <div className="tracking-state-copy"><h2>{view.title}</h2><p>{view.detail}</p></div>
      {estimate && <div className="tracking-fact">
        <span>Estimated delivery</span>
        <strong>{dateLabel.format(new Date(estimate.from))} – {dateLabel.format(new Date(estimate.to))}</strong>
      </div>}
      {(delivered || cancelled) && updatedAt && <div className="tracking-fact">
        <span>{delivered ? 'Delivered on' : 'Cancelled on'}</span>
        <strong><time dateTime={updatedAt}>{timeLabel.format(new Date(updatedAt))}</time></strong>
      </div>}
    </div>
    {current >= 0 && <ol className="delivery-journey" aria-label="Delivery progress">
      {deliverySteps.map(({ status, label, icon: Icon }, index) => {
        const complete = index < current || delivered
        const active = index === current
        return <li key={status} className={active ? 'current' : complete ? 'complete' : ''}
          aria-current={active ? 'step' : undefined}>
          {complete ? <Check size={19} aria-hidden="true" /> : <Icon size={19} aria-hidden="true" />}
          <span>{label}</span>
        </li>
      })}
    </ol>}
  </section>
}

export function OrderItems({ items }) {
  return <ul className="purchased-items">{items.map(item => <li key={item.id} className="purchased-item">
    <ProductImage src={item.product_image_url} name="" loading="lazy" />
    <div><strong>{item.product_name}</strong><small>Size {item.size} · Qty {item.quantity}</small></div>
    <strong>{money(Number(item.price) * item.quantity)}</strong>
  </li>)}</ul>
}

export function OrderConversation({ orderId, admin = false, onSent }) {
  const url = (admin ? '/admin/orders/' : '/orders/') + orderId + '/messages'
  const { data, error, reload } = useResource(url, orderRefreshMs)
  const [body, setBody] = useState('')
  const [busy, setBusy] = useState(false)
  const [feedback, setFeedback] = useState('')
  const [failure, setFailure] = useState('')
  const role = admin ? 'ADMIN' : 'USER'

  async function send(event) {
    event.preventDefault()
    const text = body.trim()
    if (!text || busy) return
    setBusy(true)
    setFeedback('')
    setFailure('')
    try {
      await api.post(url, { body: text })
      setBody('')
      setFeedback(admin ? 'Reply sent.' : 'Message sent.')
      reload()
      onSent?.()
    } catch (error) { setFailure(message(error)) }
    finally { setBusy(false) }
  }

  return <section className={'order-conversation ' + (admin ? '' : 'panel')} aria-label="Order messages">
    <div className="section-title"><h2>{admin ? 'Customer messages' : 'Questions about this order?'}</h2>
      <button className="text-link" type="button" onClick={reload}>Refresh messages</button></div>
    <ErrorBox error={error} retry={reload} />
    {!data && !error && <Loading />}
    {data?.length === 0 && <p>{admin ? 'No messages on this order yet.' : 'Send a message here and check this order for a reply from the store.'}</p>}
    {data?.length > 0 && <div role="log" aria-label="Message history"><ol className="conversation-log">
      {data.map(item => <li key={item.id} className={item.sender_role === role ? 'own-message' : ''}>
        <div className="message-meta"><strong>{item.sender_role === role ? 'You' : admin ? 'Customer' : 'Trinethra'}</strong>
          <time dateTime={item.created_at}>{timeLabel.format(new Date(item.created_at))}</time></div>
        <p>{item.body}</p>
      </li>)}
    </ol></div>}
    <form className="form-grid message-form" onSubmit={send}>
      <Field label={admin ? 'Your reply' : 'Your message'}>
        <textarea rows={3} required maxLength={1200} disabled={busy} value={body}
          onChange={event => { setBody(event.target.value); setFeedback('') }} />
      </Field>
      <ErrorBox error={failure} />
      <div className="message-actions"><button className="button primary" disabled={!body.trim() || busy}>
        {busy ? 'Sending…' : admin ? 'Send reply' : 'Send message'}</button>
        <span role="status">{feedback}</span>
      </div>
    </form>
  </section>
}

