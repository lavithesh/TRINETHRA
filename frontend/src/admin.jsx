import { useState } from 'react'
import { Link, NavLink, Outlet, useNavigate, useParams } from 'react-router-dom'
import { Boxes, LayoutDashboard, LogOut, Package, Plus, Search, ShoppingBag, Users, Wallet } from 'lucide-react'
import { api, message, useResource, useShop } from './state'
import { OrderBadge, OrderConversation, OrderItems, OrderTracking, orderRefreshMs } from './order'
import { Address } from './purchase'
import { Brand, categories, Empty, ErrorBox, Field, Loading, money, ProductImage, statusText } from './ui'

const tabs = [['Overview', '/admin', LayoutDashboard], ['Products', '/admin/products', Boxes],
  ['Orders', '/admin/orders', ShoppingBag], ['Customers', '/admin/customers', Users]]

export function AdminShell() {
  const { logout, notify } = useShop()
  const navigate = useNavigate()
  async function signOut() {
    try { await logout(); navigate('/admin/login') } catch (error) { notify(message(error)) }
  }
  return <div className="admin-shell">
    <header className="admin-header"><div className="wrap header-row"><Brand /><div className="header-tools">
      <Link className="text-link" to="/">View store</Link><button className="icon" aria-label="Sign out" onClick={signOut}><LogOut size={20} /></button></div></div></header>
    <div className="wrap admin-layout"><nav className="admin-nav" aria-label="Admin navigation">
      {tabs.map(([name, url, Icon]) => <NavLink key={url} to={url} end={url === '/admin'}><Icon size={19} />{name}</NavLink>)}
    </nav><main className="admin-content"><Outlet /></main></div>
  </div>
}

const metrics = [
  ['Total products', 'total_products', Boxes], ['Customers', 'total_customers', Users],
  ['Total orders', 'total_orders', ShoppingBag], ['Successful sales', 'successful_sales', Wallet],
  ['Pending orders', 'pending_orders', Package], ['Out of stock', 'out_of_stock', Boxes],
]

export function Dashboard() {
  const { data, error, reload } = useResource('/admin/dashboard')
  return <section className="page">
    <div className="dashboard-brand"><img src="/logo.webp" alt="Trinethra gold emblem" width="86" height="86" />
      <div><p className="eyebrow">ADMIN DASHBOARD</p><h1>TRINETHRA – Dress to Express</h1></div></div>
    <ErrorBox error={error} retry={reload} />{!data && !error && <Loading />}
    {data && <div className="metrics">{metrics.map(([label, key, Icon]) => <article className="panel metric" key={key}>
      <Icon size={23} /><p>{label}</p><strong>{key === 'successful_sales' ? money(data[key]) : data[key]}</strong></article>)}</div>}
    <div className="action-row admin-actions"><Link className="button primary" to="products/new"><Plus size={17} /> Add product</Link><Link className="button outline" to="orders">Manage orders</Link></div>
  </section>
}

export function ManageProducts() {
  const [q, setQuery] = useState('')
  const [failure, setFailure] = useState('')
  const [target, setTarget] = useState(null)
  const [busy, setBusy] = useState(false)
  const { data, error, reload } = useResource('/admin/products?' + new URLSearchParams({ q }))
  const { notify } = useShop()
  async function deactivate() {
    setBusy(true)
    setFailure('')
    try {
      await api.delete('/admin/products/' + target.id)
      setTarget(null)
      notify('Product removed from the store.')
      reload()
    } catch (error) { setFailure(message(error)) }
    finally { setBusy(false) }
  }
  return <section className="page"><div className="section-title"><h1>Products</h1><Link className="button primary" to="new"><Plus size={17} /> Add product</Link></div>
    <label className="search"><Search size={17} /><input type="search" placeholder="Find a product" aria-label="Find a product" maxLength={100} value={q} onChange={event => setQuery(event.target.value)} /></label>
    <ErrorBox error={error} retry={reload} />{!data && !error && <Loading />}
    {data?.length === 0 && <Empty title="No products found" />}
    <div className="order-list">{data?.map(product => <article className="panel admin-product" key={product.id}>
      <ProductImage src={product.image_url} name={product.name} loading="lazy" /><div><h3>{product.name}</h3><p>{product.category} · {money(product.selling_price)} · {product.is_active ? 'Active' : 'Removed'}</p></div>
      <div className="action-row"><Link className="button outline" to={String(product.id)}>{product.is_active ? 'Edit' : 'View'}</Link>
        {product.is_active && <button className="button outline" onClick={() => { setFailure(''); setTarget(product) }}>Remove</button>}</div>
    </article>)}</div>
    {target && <div className="dialog-overlay"><section className="panel dialog" role="dialog" aria-modal="true" aria-labelledby="dialog-title">
      <h2 id="dialog-title">Remove {target.name}?</h2><p>Customers can still see this product in previous orders.</p>
      <ErrorBox error={failure} /><div className="action-row"><button className="button outline" autoFocus disabled={busy} onClick={() => setTarget(null)}>Cancel</button><button className="button primary" disabled={busy} onClick={deactivate}>{busy ? 'Removing…' : 'Remove product'}</button></div>
    </section></div>}
  </section>
}

const sizes = ['XS', 'S', 'M', 'L', 'XL', 'XXL', 'Free Size']

function ProductForm({ product }) {
  const [selected, setSelected] = useState(Object.fromEntries(product?.sizes.map(item => [item.size, item.stock]) || []))
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const { notify } = useShop()
  const navigate = useNavigate()
  const inactive = product?.is_active === false
  function toggle(size) {
    setSelected(current => {
      const updated = { ...current }
      if (size in updated) delete updated[size]
      else updated[size] = 0
      return updated
    })
  }
  async function save(event) {
    event.preventDefault()
    setError('')
    const form = new FormData(event.currentTarget)
    const fields = Object.fromEntries(form)
    delete fields.image
    fields.original_price ||= null
    fields.sizes = sizes.filter(size => size in selected).map(size => ({ size, stock: Number(selected[size]) }))
    if (!fields.sizes.length) return setError('Select at least one size.')
    const request = new FormData()
    request.append('data', JSON.stringify(fields))
    const image = form.get('image')
    if (image?.size) request.append('image', image)
    setBusy(true)
    try {
      await api.request({ method: product ? 'put' : 'post', url: '/admin/products' + (product ? '/' + product.id : ''), data: request })
      notify(product ? 'Product updated.' : 'Product added.')
      navigate('/admin/products')
    } catch (error) { setError(message(error)) }
    finally { setBusy(false) }
  }
  return <form className="panel form-grid" onSubmit={save}>
    <fieldset className="form-grid" disabled={inactive || busy}>
      <Field label="Product name" name="name" required maxLength={120} defaultValue={product?.name} />
      <Field label="Description"><textarea name="description" rows={4} required maxLength={3000} defaultValue={product?.description} /></Field>
      <Field label="Category"><select name="category" defaultValue={product?.category}>{categories.map(category => <option key={category}>{category}</option>)}</select></Field>
      <div className="form-grid two">
        <Field label="Selling price (₹)" name="selling_price" type="number" min={0.01} step={0.01} required defaultValue={product?.selling_price} />
        <Field label="Original price (optional)" name="original_price" type="number" min={0.01} step={0.01} defaultValue={product?.original_price ?? undefined} />
      </div>
      {!inactive && <Field label={product ? 'Replace image (optional)' : 'Product image'} name="image" type="file" accept="image/jpeg,image/png,image/webp" required={!product} />}
      {product?.image_url && <ProductImage className="edit-image" src={product.image_url} name={product.name} />}
      <h2>Sizes and available stock</h2><div className="size-list">{sizes.map(size => <div key={size}>
        <label className="size-check"><input type="checkbox" checked={size in selected} onChange={() => toggle(size)} />{size}</label>
        {size in selected && <input type="number" min="0" max="100000" required aria-label={'Stock for ' + size} value={selected[size]} onChange={event => setSelected({ ...selected, [size]: event.target.value })} />}</div>)}</div>
    </fieldset>
    <ErrorBox error={error} />{!inactive && <button className="button primary" disabled={busy}>{busy ? 'Saving…' : 'Save product'}</button>}
  </form>
}

export function EditProduct() {
  const { id } = useParams()
  const { data, error, reload } = useResource(id ? '/admin/products/' + id : null)
  return <section className="page"><Link className="text-link" to="/admin/products">All products</Link>
    <h1>{id ? data?.is_active === false ? 'Removed product' : 'Edit product' : 'Add product'}</h1>
    <ErrorBox error={error} retry={reload} />
    {id && !data && !error && <Loading />}{(!id || data) && <ProductForm key={id || 'new'} product={data} />}
  </section>
}

const orderStatuses = ['PLACED', 'PROCESSING', 'SHIPPED', 'DELIVERED', 'CANCELLED']

function AdminOrder({ order, onUpdate }) {
  const [open, setOpen] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const { notify } = useShop()
  async function update(event) {
    setBusy(true)
    setError('')
    try {
      const { data } = await api.patch('/admin/orders/' + order.id + '/status', { order_status: event.target.value })
      notify(data.reference + ' marked ' + statusText(data.order_status).toLowerCase() + '.')
      onUpdate()
    } catch (error) { setError(message(error)) }
    finally { setBusy(false) }
  }
  return <details className="panel admin-order" open={open} onToggle={event => setOpen(event.currentTarget.open)}>
    <summary><strong>{order.reference} · {order.customer_name}</strong>
      <span className="admin-order-meta"><OrderBadge status={order.order_status} />
        <span>{money(order.total_amount)} · {statusText(order.payment_status)}</span>
        {order.needs_reply && <span className="reply-badge">Needs a reply</span>}
      </span>
    </summary>
    {open && <div className="order-info">
      {order.payment_status === 'PAID' && <div className="order-status-field"><Field label="Order status">
        <select aria-label="Order status" disabled={busy} value={order.order_status} onChange={update}>
          {orderStatuses.map(status => <option key={status} value={status}>{statusText(status)}</option>)}
        </select>
      </Field></div>}
      <ErrorBox error={error} />
      <OrderTracking order={order} />
      <OrderItems items={order.items} />
      <Address order={order} />
      <p>Payment {statusText(order.payment_status)}{order.razorpay_payment_id && ' · ' + order.razorpay_payment_id}</p>
      <OrderConversation orderId={order.id} admin onSent={onUpdate} />
    </div>}
  </details>
}

export function ManageOrders() {
  const { data, error, reload } = useResource('/admin/orders', orderRefreshMs)
  const orders = data && [...data].sort((a, b) => Number(b.needs_reply) - Number(a.needs_reply))
  return <section className="page"><h1>Orders</h1><ErrorBox error={error} retry={reload} />{!data && !error && <Loading />}
    {data?.length === 0 && <Empty title="No orders yet" />}
    <div className="order-list">{orders?.map(order => <AdminOrder key={order.id} order={order} onUpdate={reload} />)}</div>
  </section>
}

export function Customers() {
  const { data, error, reload } = useResource('/admin/customers')
  return <section className="page"><h1>Customers</h1><ErrorBox error={error} retry={reload} />{!data && !error && <Loading />}
    {data?.length === 0 && <Empty title="No registered customers" />}
    <div className="order-list">{data?.map(customer => <article className="panel customer" key={customer.id}>
      <strong>{customer.name}</strong><span>{customer.email}</span><span>{customer.phone}</span>
    </article>)}</div>
  </section>
}

