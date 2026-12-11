import { useState } from 'react'
import { Link } from 'react-router-dom'
import { LoaderCircle, PackageOpen } from 'lucide-react'

export const categories = ['Dresses', 'Sarees', 'Festive Wear']
const inr = new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', maximumFractionDigits: 2, minimumFractionDigits: 0 })
export const money = value => inr.format(value)
export const statusText = value => ({ PENDING: 'Pending', PLACED: 'Order placed', PAID: 'Paid', PROCESSING: 'Processing',
  SHIPPED: 'Shipping', DELIVERED: 'Delivered', CANCELLED: 'Cancelled', EXPIRED: 'Expired', REVIEW: 'Payment under review' })[value] || value

export function Brand() {
  return <Link className="brand" to="/" aria-label="Trinethra home">
    <img src="/logo.webp" alt="" width="49" height="49" />
    <span><strong>TRINETHRA</strong><small>DRESS TO EXPRESS</small></span>
  </Link>
}

export function Loading() {
  return <div className="empty" role="status"><LoaderCircle className="spinner" /> Loading…</div>
}

export function Empty({ title, description, link, action }) {
  return <section className="empty"><PackageOpen size={30} /><h2>{title}</h2>
    {description && <p>{description}</p>}
    {link && <Link className="button primary" to={link}>{action}</Link>}
  </section>
}

export function ErrorBox({ error, retry }) {
  return error && <div className="error" role="alert">{error} {retry && <button type="button" className="text-link" onClick={retry}>Try again</button>}</div>
}

export function Field({ label, children, ...props }) {
  return <label className="field"><span>{label}</span>{children || <input {...props} />}</label>
}

export function ProductImage({ src, name, ...props }) {
  const [failedSource, setFailedSource] = useState(null)
  if (!src || failedSource === src) {
    return <div className="missing-image" aria-hidden="true"><PackageOpen /></div>
  }
  return <img src={src} alt={name} decoding="async" {...props} onError={() => setFailedSource(src)} />
}

