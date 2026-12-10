import { useState } from 'react'
import { Check, Clock3, PackageCheck, Truck, XCircle } from 'lucide-react'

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

const steps = [
  ['PLACED', 'Placed'],
  ['PROCESSING', 'Processing'],
  ['SHIPPED', 'Dispatched'],
]

export function OrderTracking({ order }) {
  const status = order.order_status
  const delivered = status === 'DELIVERED'
  const cancelled = status === 'CANCELLED'
  const current = delivered ? 2 : steps.findIndex(([step]) => step === status)
  const estimate = order.estimated_delivery

  return <section className="panel order-tracking" aria-label="Order tracking" aria-live="polite">
    <div className="section-title"><h2>Order tracking</h2><OrderBadge status={status} /></div>
    {cancelled ? <div className="tracking-callout tracking-cancelled">
      <XCircle size={21} aria-hidden="true" /><div><strong>Order cancelled</strong>
        <p>{order.payment_status === 'EXPIRED' ? 'The payment window expired.' : 'This order will not be delivered.'}</p></div>
    </div> : current >= 0 && <>
      <ol className="order-steps" aria-label="Delivery progress">
        {steps.map(([step, label], index) => {
          const complete = index < current || delivered
          const active = index === current && !delivered
          return <li key={step} className={complete ? 'complete' : active ? 'current' : ''}
            aria-current={active ? 'step' : undefined}>
            <span className="step-dot" aria-hidden="true">{complete && <Check size={14} />}</span>
            <span>{label}</span>
          </li>
        })}
      </ol>
      {delivered ? <div className="tracking-callout tracking-delivered"><PackageCheck size={21} aria-hidden="true" />
        <div><strong>Delivered</strong><p>Your order has been delivered.</p></div></div>
        : estimate && <div className="tracking-callout"><Truck size={21} aria-hidden="true" />
          <div><strong>Estimated delivery {dateLabel.format(new Date(estimate.from))} – {dateLabel.format(new Date(estimate.to))}</strong>
            <p>Usually 4–5 days from order placement.</p></div></div>}
    </>}
    {!cancelled && current < 0 && <p>The tracker will update after your payment is confirmed.</p>}
    {order.status_updated_at && <p className="tracking-updated"><Clock3 size={14} aria-hidden="true" />
      Updated <time dateTime={order.status_updated_at}>{timeLabel.format(new Date(order.status_updated_at))}</time>
    </p>}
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

