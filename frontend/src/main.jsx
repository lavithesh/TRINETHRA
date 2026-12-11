import { createRoot } from 'react-dom/client'
import { BrowserRouter, Navigate, Outlet, Route, Routes, useLocation } from 'react-router-dom'
import { lazy, Suspense, useEffect } from 'react'
import { ShopProvider, useShop } from './state'
import { Home, Catalog, ProductPage, ShopShell } from './store'
import { Account, Bag, Checkout, History, OrderPage } from './purchase'
import { Empty, Loading } from './ui'
import './index.css'

const adminPage = name => lazy(() => import('./admin').then(module => ({ default: module[name] })))
const AdminShell = adminPage('AdminShell')
const Dashboard = adminPage('Dashboard')
const ManageProducts = adminPage('ManageProducts')
const EditProduct = adminPage('EditProduct')
const ManageOrders = adminPage('ManageOrders')
const Customers = adminPage('Customers')

function Require({ admin = false }) {
  const { ready, user } = useShop()
  const { pathname, search } = useLocation()
  if (!ready) return <Loading />
  if (admin && user?.role !== 'ADMIN') return <Navigate to="/admin/login" replace />
  if (!user) return <Navigate to="/login" state={{ back: pathname + search }} replace />
  return <Outlet />
}

function App() {
  const { pathname, hash } = useLocation()
  useEffect(() => {
    if (hash) document.getElementById(hash.slice(1))?.scrollIntoView()
    else window.scrollTo(0, 0)
  }, [pathname, hash])
  return <Routes>
    <Route element={<ShopShell />}>
      <Route index element={<Home />} />
      <Route path="shop" element={<Catalog />} />
      <Route path="products/:id" element={<ProductPage />} />
      <Route path="login" element={<Account />} />
      <Route path="register" element={<Account register />} />
      <Route path="bag" element={<Bag />} />
      <Route element={<Require />}>
        <Route path="checkout" element={<Checkout />} />
        <Route path="orders" element={<History />} />
        <Route path="orders/:id" element={<OrderPage />} />
      </Route>
      <Route path="*" element={<Empty title="Page unavailable" link="/" action="Back to home" />} />
    </Route>
    <Route path="admin/login" element={<Account admin />} />
    <Route element={<Require admin />}>
      <Route path="admin" element={<Suspense fallback={<Loading />}><AdminShell /></Suspense>}>
        <Route index element={<Dashboard />} />
        <Route path="products" element={<ManageProducts />} />
        <Route path="products/new" element={<EditProduct />} />
        <Route path="products/:id" element={<EditProduct />} />
        <Route path="orders" element={<ManageOrders />} />
        <Route path="customers" element={<Customers />} />
      </Route>
    </Route>
  </Routes>
}

createRoot(document.getElementById('root')).render(<BrowserRouter><ShopProvider><App /></ShopProvider></BrowserRouter>)

