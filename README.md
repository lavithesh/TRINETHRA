# TRINETHRA – Dress to Express

A mobile-first fashion store for dresses, sarees and festive wear. Customers can browse, search, choose a size, check out online and track their order. The separate admin dashboard at `/admin` shows the supplied gold emblem and manages products, inventory, orders and customers.

## Run on Windows

Use Node.js 22, Python 3.11+ and a local MySQL server. The sample configuration uses the `dress_shop` database and the local credentials supplied in the brief.

1. In MySQL Workbench, create the database:

   ```sql
   CREATE DATABASE IF NOT EXISTS dress_shop CHARACTER SET utf8mb4;
   ```

2. In PowerShell, from the project root:

   ```powershell
   cd backend
   if (!(Test-Path .env)) { Copy-Item .env.example .env }
   python -m venv .venv
   .\.venv\Scripts\python -m pip install -r requirements.txt
   ```

   Set your MySQL credentials in `backend/.env`. Set `ADMIN_EMAIL`, `ADMIN_PASSWORD` and `SESSION_SECRET` if starting from a fresh configuration. Generate values locally with `python -c "import secrets; print(secrets.token_urlsafe(48))"`. Use distinct values. Keep this file private. This workspace's generated admin password is in that local file.

3. Migrate, seed and start the API:

   ```powershell
   .\.venv\Scripts\python -m alembic upgrade head
   .\.venv\Scripts\python -m app.seed --samples
   .\.venv\Scripts\python -m uvicorn app.main:app --port 8000
   ```

4. In a second PowerShell window, from the project root:

   ```powershell
   cd frontend
   npm ci
   npm run dev
   ```

Open the [store](http://localhost:5173), the [admin sign-in](http://localhost:5173/admin) or the [API documentation](http://localhost:8000/docs). Sign in to the admin panel with the values in `backend/.env`. The sample catalog uses four generated photos and sample inventory. Run `python -m app.seed` without `--samples` when setting up a real catalog.

For a phone on the same Wi-Fi, open the Network URL printed by Vite and set `FRONTEND_URL` in `backend/.env` to that exact origin before restarting the API. Vite proxies the API on the same origin. The local firewall must allow access to the frontend port.

## Cloudinary and Razorpay test mode

- Set all three `CLOUDINARY_*` variables in the backend environment to create products with uploaded images. The admin accepts JPEG, PNG and WebP up to 5 MB. Cloudinary serves optimized variants and the database stores the secure URL and public ID. Images used in order history are retained.
- Set `RAZORPAY_KEY_ID` and `RAZORPAY_KEY_SECRET` to Razorpay test credentials and enable automatic payment capture in the Razorpay dashboard. Checkout uses the public key supplied by the backend. Razorpay determines available online methods, including UPI and eligible UPI apps, cards and net banking. [Razorpay Checkout integration](https://razorpay.com/docs/payments/payment-gateway/web-integration/standard/integration-steps/)
- Configure a webhook for `payment.captured` at the public backend URL followed by `/api/payment/webhook`. Set the matching `RAZORPAY_WEBHOOK_SECRET` in the backend. [Razorpay webhook setup](https://razorpay.com/docs/webhooks/)
- For a simulated payment, choose Netbanking and select Success on Razorpay's mock bank page. If UPI offers an ID field, enter `success@razorpay`. A PhonePe or other UPI app scan of a Checkout payment QR requires an activated Razorpay account and Live Mode keys. [Razorpay test payments and go-live checklist](https://razorpay.com/docs/payments/payment-gateway/web-integration/standard/integration-steps#2-test-integration)
- Run a test payment and confirm the order switches to Paid and Placed, the bag is updated, and the order appears in admin. Expired unpaid reservations release stock when the store next checks inventory or orders. If a payment arrives after expiry and the stock has been taken, its captured payment ID appears in Admin Orders as Payment under review. Resolve that order or initiate a refund in Razorpay before fulfilling it.
- Set `DELIVERY_CHARGE` in rupees if delivery is chargeable. It defaults to zero. The backend determines prices, stock and delivery totals.

## Track orders and reply to customers

Customers can open **My orders** to find purchases by product name and their TRINETHRA reference (for example, `TRI-26-00001`). The order page shows the Order placed → Processing → Shipping → Delivered tracker and an estimated window of 4–5 calendar days from placement. Delivery confirmation replaces the estimate after delivery. Cancelled orders show their cancellation status and retain the order conversation.

In **Admin → Orders**, open an order and select its status. Orders with an unanswered customer message appear first and show **Needs a reply**. Replies are saved on that order and visible to its customer.

For an existing database, apply the latest migration with `python -m alembic upgrade head` before starting the updated API.

## Run the workflow tests

From the backend folder, install the development dependencies and run the suite. It uses a temporary database and substitutes test responses for Cloudinary and Razorpay.

```powershell
.\.venv\Scripts\python -m pip install -r requirements-dev.txt
.\.venv\Scripts\python -m unittest discover -s tests -v
```

## Deploy on Vercel

1. Push the project to a single Git repository. Keep `backend/.env` out of Git.
2. Provision hosted MySQL and create `dress_shop`. Set the hosted `DB_*` variables and any required CA path via `DB_SSL_CA`. Alternatively, supply a SQLAlchemy `DATABASE_URL` using the `mysql+pymysql` driver and the provider's TLS settings.
3. In an environment that can reach hosted MySQL, run `python -m alembic upgrade head` and `python -m app.seed` from `backend` with the production variables. These commands create tables and the environment-defined admin account.
4. Create a Vercel project with root directory `backend` and framework FastAPI. Set the database, Cloudinary, Razorpay, `FRONTEND_URL`, `SESSION_SECRET` and `APP_ENV=production` environment variables. The entry point is `backend/main.py`. [Vercel FastAPI guide](https://vercel.com/docs/frameworks/backend/fastapi)
5. In `frontend/vercel.json`, replace `YOUR-BACKEND.vercel.app` with the deployed API hostname. Create the second Vercel project with root directory `frontend`, framework Vite, build command `npm run build` and output directory `dist`. Leave `VITE_API_URL` at `/api` or unset so the API and browser share an origin. Update the backend `FRONTEND_URL` to the final frontend origin and redeploy it if the URL changed. [Vercel rewrite configuration](https://vercel.com/docs/rewrites)
6. Test the public URL and a Razorpay test payment. Generate the customer QR code using the public storefront URL. Scan it with the phone camera to open the shop before sharing it:

   ```powershell
   npm exec --yes --package=qrcode -- qrcode -o trinethra-shop-qr.png "https://YOUR-FRONTEND.vercel.app"
   ```


## Sample catalog artwork

The storefront uses the supplied logo at `frontend/public/logo.webp`. The sample photos at `frontend/public/catalog` were made with the built-in ImageGen tool and are included for local testing.

> Fashion ecommerce sample catalog contact sheet, strict 2 by 2 edge-to-edge grid of four completely separate equal rectangle editorial fashion photographs, no gutters, no text. Top left Indian woman wearing a deep wine embroidered flowing Anarkali with dupatta against a sandstone arch, top right woman in a mustard gold silk saree against warm plaster, bottom left woman in a dusty rose embroidered festive lehenga, bottom right woman in a sage green floral printed long dress. Warm natural daylight, premium Indian fashion, full length silhouettes, show fabric details, centered in each quadrant, realistic commercial photography.

