import { useEffect, useRef, useState } from 'react'
import { Link, NavLink, Outlet, useLocation, useNavigate, useSearchParams } from 'react-router-dom'
import { CreditCard, Menu, PackageCheck, Search, ShoppingBag, Sparkles, UserRound, X } from 'lucide-react'
import { useResource, useShop, message } from './state'
import { Brand, categories, Empty, ErrorBox, Loading, money, ProductImage } from './ui'

const categoryUrl = category => '/shop?category=' + encodeURIComponent(category)

function SearchForm() {
  const navigate = useNavigate()
  const { pathname, search: locationSearch } = useLocation()
  const params = new URLSearchParams(pathname === '/shop' ? locationSearch : '')
  const query = params.get('q') || ''
  return <form className="search" role="search" onSubmit={event => {
    event.preventDefault()
    const search = new FormData(event.currentTarget).get('q').trim()
    if (search) params.set('q', search)
    else params.delete('q')
    navigate(params.size ? '/shop?' + params : '/shop')
  }}>
    <input key={query} defaultValue={query} type="search" name="q" placeholder="Search styles" aria-label="Search the collection" maxLength={100} />
    <button className="search-submit" aria-label="Search"><Search size={19} aria-hidden="true" /></button>
  </form>
}

export function ShopShell() {
  const { user, cart } = useShop()
  const { pathname, search } = useLocation()
  const [menu, setMenu] = useState(false)
  const menuButton = useRef(null)
  useEffect(() => setMenu(false), [pathname, search])
  const count = cart.reduce((sum, item) => sum + item.quantity, 0)
  return <>
    <div className="announcement"><Sparkles size={13} /> The Festive Edit is here <Link to={categoryUrl('Festive Wear')}>Explore the collection</Link></div>
    <a className="skip-link" href="#main">Skip to content</a>
    <header className="site-header" onKeyDown={event => {
      if (menu && event.key === 'Escape') {
        setMenu(false)
        menuButton.current?.focus()
      }
    }}>
      <div className="header-row wrap">
        <button ref={menuButton} className="icon mobile-menu" type="button" aria-label={menu ? 'Close navigation' : 'Open navigation'} aria-expanded={menu} aria-controls={menu ? 'mobile-navigation' : undefined} onClick={() => setMenu(!menu)}>{menu ? <X /> : <Menu />}</button>
        <Brand />
        <nav className="desktop-nav" aria-label="Main navigation">
          <NavLink end to="/">Home</NavLink>
          <NavLink to="/shop">Shop</NavLink>
          {categories.map(category => <Link key={category} to={categoryUrl(category)}>{category}</Link>)}
        </nav>
        <div className="header-tools">
          <SearchForm />
          <Link className="icon account-link" to={user ? '/orders' : '/login'} aria-label={user ? 'My account' : 'Sign in'}><UserRound size={21} /></Link>
          <Link className="icon bag-icon" to="/bag" aria-label={'Shopping bag, ' + count + ' items'}><ShoppingBag size={21} />{count > 0 && <span>{count}</span>}</Link>
        </div>
      </div>
      {menu && <nav id="mobile-navigation" className="mobile-nav wrap" aria-label="Mobile navigation">
        <SearchForm /><Link to="/">Home</Link><Link to="/shop">Shop all</Link>
        {categories.map(category => <Link key={category} to={categoryUrl(category)}>{category}</Link>)}
        {!user && <Link to="/register">Create account</Link>}
      </nav>}
    </header>
    <main id="main" tabIndex={-1}><Outlet /></main>
    <footer><div className="wrap footer-grid"><div><Brand /><p>Dresses, sarees and festive wear for the moments you make your own.</p></div>
      <div><strong>Shop</strong>{categories.map(category => <Link key={category} to={categoryUrl(category)}>{category}</Link>)}</div>
      <div><strong>Your account</strong><Link to="/orders">My orders</Link><Link to="/bag">Shopping bag</Link>{!user && <Link to="/register">Create account</Link>}<Link to="/admin">Admin</Link></div>
    </div><div className="wrap footer-end">© {new Date().getFullYear()} Trinethra</div></footer>
  </>
}

function ProductActions({ product, detailed = false }) {
  const { user, ready, notify, updateCart } = useShop()
  const navigate = useNavigate()
  const location = useLocation()
  const available = product.sizes.filter(item => item.stock > 0)
  const [choice, setChoice] = useState('')
  const [quantity, setQuantity] = useState(1)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const variant = available.find(item => String(item.id) === choice) || available[0]
  const max = Math.min(20, variant?.stock || 0)
  const amount = Math.min(quantity, max)
  async function act(buy) {
    if (!variant || busy) return
    const item = { product_size_id: variant.id, quantity: amount }
    const checkout = '/checkout?' + new URLSearchParams({ product: product.id, size: variant.id, quantity: amount })
    if (!user) return navigate('/login', { state: { back: buy ? checkout : location.pathname + location.search, item: buy ? null : item } })
    if (buy) return navigate(checkout)
    setBusy(true)
    setError('')
    try {
      await updateCart('post', '', item)
      notify(product.name + ' added to your bag.')
    } catch (error) { setError(message(error)) }
    finally { setBusy(false) }
  }
  return <div className="product-actions">
    {variant ? <div className="product-options"><label><span className="sr-only">Size for {product.name}</span><select value={variant.id} onChange={event => { setChoice(event.target.value); setQuantity(1) }}>
      {product.sizes.map(item => <option key={item.id} value={item.id} disabled={!item.stock}>{item.size}{!item.stock ? ' · Sold out' : ''}</option>)}
    </select></label>
      {detailed ? <label><span className="sr-only">Quantity</span><select value={amount} onChange={event => setQuantity(Number(event.target.value))}>
        {Array.from({ length: max }, (_, index) => <option key={index} value={index + 1}>Qty {index + 1}</option>)}
      </select></label> : <small className="stock">In stock</small>}
    </div> : <p className="stock unavailable">Sold out</p>}
    <div className="action-row"><button className="button outline" disabled={!ready || !variant || busy} onClick={() => act(false)}>{busy ? 'Adding…' : 'Add to Bag'}</button>
      <button className="button primary" disabled={!ready || !variant || busy} onClick={() => act(true)}>Buy Now</button></div>
    <ErrorBox error={error} />
  </div>
}

function Price({ product }) {
  return <div className="price"><strong>{money(product.selling_price)}</strong>
    {Number(product.original_price) > Number(product.selling_price) && <del>{money(product.original_price)}</del>}</div>
}

function ProductGrid({ products }) {
  return <div className="product-grid">{products.map(product => <article className="product-card" key={product.id}>
    <Link className="card-image" to={'/products/' + product.id} aria-label={product.name}>
      <ProductImage src={product.image_url} name={product.name} loading="lazy" />
    </Link>
    <div className="card-body"><p className="card-category">{product.category}</p><h3><Link to={'/products/' + product.id}>{product.name}</Link></h3>
      <Price product={product} /><ProductActions product={product} /></div>
  </article>)}</div>
}

function CatalogLoading() {
  return <div role="status" className="product-grid" aria-label="Loading products">
    {Array.from({ length: 4 }, (_, index) => <div key={index} className="product-card product-placeholder" aria-hidden="true">
      <div className="card-image" /><div className="card-body"><span /><span /><span /></div>
    </div>)}
  </div>
}

export function Home() {
  const { data, error, reload } = useResource('/products')
  return <>
    <div className="wrap home-search"><SearchForm /></div>
    <section className="hero wrap">
      <div className="hero-copy">
        <p className="eyebrow"><span /> THE FESTIVE EDIT</p>
        <h1>Dress to <em>Express.</em></h1>
        <p>Graceful sarees, flowing dresses and festive favourites for every kind of celebration.</p>
        <Link className="button primary" to="/shop">Shop the Collection <ShoppingBag size={17} /></Link>
      </div>
      <div className="hero-media"><img src="/catalog/wine.webp" alt="Garnet Anarkali with gold embroidery and matching dupatta" fetchPriority="high" /></div>
    </section>
    <div className="wrap benefits"><span><Sparkles /> Dresses, sarees & festive wear</span><span><CreditCard /> Online payments via Razorpay</span><span><PackageCheck /> Track your order online</span></div>
    <section className="wrap collection">
      <div className="section-title"><div><p className="eyebrow">THE COLLECTION</p><h2>Shop new arrivals</h2></div><Link className="text-link all-link" to="/shop">View all</Link></div>
      <nav className="chips" aria-label="Shop by category"><Link className="selected" to="/shop">All styles</Link>{categories.map(category => <Link key={category} to={categoryUrl(category)}>{category}</Link>)}</nav>
      <ErrorBox error={error} retry={reload} />
      {!data && !error && <CatalogLoading />}
      {data?.length === 0 && <Empty title="The collection is coming soon" />}
      {data?.length > 0 && <ProductGrid products={data.slice(0, 4)} />}
    </section>
    <section className="wrap browse-section"><h2>Find your style</h2><div className="browse-grid">
      {categories.map((category, index) => <Link to={categoryUrl(category)} key={category}><img src={'/catalog/' + ['sage', 'gold', 'rose'][index] + '.webp'} alt="" loading="lazy" /><span>{category}</span></Link>)}
    </div></section>
  </>
}

export function Catalog() {
  const [params, setParams] = useSearchParams()
  const q = (params.get('q') || '').trim().slice(0, 100)
  const selected = params.get('category')
  const current = categories.includes(selected) ? selected : ''
  const filters = new URLSearchParams({ ...(q ? { q } : {}), ...(current ? { category: current } : {}) })
  const { data, error, reload } = useResource(filters.size ? '/products?' + filters : '/products')
  function filter(category) { setParams({ ...(q ? { q } : {}), ...(category ? { category } : {}) }) }
  return <section className="wrap page collection"><p className="eyebrow">TRINETHRA COLLECTION</p><h1>{current || 'Shop all styles'}</h1>
    <SearchForm />
    {q && <p>Search results for “{q}” <button className="text-link" onClick={() => setParams(current ? { category: current } : {})}>Clear</button></p>}
    <div className="chips" aria-label="Filter by category">{['', ...categories].map(category => <button onClick={() => filter(category)} key={category} aria-pressed={current === category} className={current === category ? 'selected' : ''}>{category || 'All styles'}</button>)}</div>
    <ErrorBox error={error} retry={reload} />
    {!data && !error && <CatalogLoading />}
    {data?.length > 0 && <p className="catalog-count" role="status">{data.length} {data.length === 1 ? 'style' : 'styles'}</p>}
    {data?.length === 0 && <Empty title="No styles found" description="Try a different search or category." link="/shop" action="Browse all styles" />}
    {data?.length > 0 && <ProductGrid products={data} />}
  </section>
}

export function ProductPage() {
  const id = useLocation().pathname.split('/').pop()
  const { data: product, error, reload } = useResource('/products/' + encodeURIComponent(id))
  return <div className="wrap page"><Link className="text-link" to="/shop">Back to collection</Link>
    <ErrorBox error={error} retry={reload} />
    {!product && !error && <Loading />}
    {product && <article className="product-detail"><div className="detail-image"><ProductImage src={product.image_url} name={product.name} fetchPriority="high" /></div>
      <div className="detail-copy"><p className="eyebrow">{product.category}</p><h1>{product.name}</h1><Price product={product} /><p>{product.description}</p>
        <ProductActions key={product.id} product={product} detailed /></div></article>}
  </div>
}

