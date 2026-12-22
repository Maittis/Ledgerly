# Ledgerly Team • Zambia

Open demo.html in a browser to explore sample data. The demo resets on refresh.
Use one server for everyone. This edition starts with an empty database. Your offline file remains separate and does not sync or import automatically.

## Start on a computer

Install Python 3.11 or newer. Extract the ZIP to a private writable folder. Open a terminal there and run the following commands. On Windows you can substitute py for python.

    python -m pip install -r requirements.txt
    python server.py init
    python server.py

Choose a unique owner password of 12 to 128 characters during setup. Visit http://127.0.0.1:8080 on that computer and sign in as **owner**. Running init again resets that password and signs out the owner. Keep access to the computer restricted.

## Connect other devices

The default server accepts connections only on the host computer. For staff access, use one always-on host with persistent disk and HTTPS. For example, on a server with a domain you control pointing to it, install Caddy and use this Caddyfile with your own domain.

    ledger.example.com {
        reverse_proxy 127.0.0.1:8080
    }

Set HTTPS=1 in the Python service environment before starting it behind HTTPS. Run the server and Caddy as managed services. Allow HTTPS and any required certificate issuance traffic. Keep port 8080 private. A private network with a trusted HTTPS proxy also works. Use the resulting HTTPS address in each phone browser. Do not distribute database files or run separate copies. No hosting or domain is included.

## Daily use

1. As owner choose Add business. Pick Pharmacy, Auto spares, Bus transport or General.
2. Under Staff access create a separate username and unique initial password for each person. Select their business carefully. Share credentials privately and have each person change their password. Disabling access invalidates sessions. Use separate browser profiles for different accounts on the same device.
3. Staff choose Add new and Transaction. Enter the full ZMW total. For revenue enter quantities sold or passenger numbers to populate the operational count. Omitted quantities count as zero. Use one fare entry per trip when counting passengers. Expense quantities do not count.
4. Staff can see all financial records, tasks and contacts within their assigned business. They can add entries and mark tasks complete. Only the owner can delete entries. Correct mistakes by deleting the incorrect entry and adding a replacement. Deletions are permanent.
5. The owner can switch businesses or select All businesses. Latest entries shows the last six transactions across dates. Financial totals cover the selected calendar months including the current month. Transactions shows all dates. Visible dashboards check for updates every ten seconds while forms are closed. Sign out when finished.

## Care and limits

Run python server.py backup regularly. Secure the resulting SQLite file as it contains business data, password hashes and sessions. To restore, stop the service, preserve the existing ledger.sqlite, replace it with a trusted backup, clear the sessions table using SQLite and restart. Use encrypted storage and restrict backups to the owner.

Designed for a small team. The app fetches all permitted records and uses one database. It does not provide dispensing, patient records, ticket issuance, payroll or statutory accounts. Do not enter identifiable patient information. Review access, security, backups and applicable requirements before using real financial or regulated data.

## Reports and daily closing

Back up your database before upgrading. Replace index.html and server.py together, retain ledger.sqlite and restart. Earlier transactions remain available. Historical free-text entries may lack structured stock, payment or trip details.

Open Reports. Pick a day, a Monday–Sunday week, a calendar month or a custom range up to 366 days. Use the date picker for earlier periods. Prior sales use the preceding equal-length period or previous calendar month. An incomplete period compares against the full prior period. Profit means recorded revenue minus recorded expenses. Cash sales include only revenue explicitly marked Cash. Staff activity counts financial entries. Use Excel for a workbook or Print / PDF and choose Save as PDF in a compatible browser.

For a pharmacy or parts shop, use Receive stock for opening quantities and deliveries. Record purchases separately as expenses. Match product names and batch or part numbers exactly when recording sales. Always enter quantities. Remaining units are cumulative through the report end date. Negative balances flag missing stock history. Expiry alerts cover the next 30 days from report end. Parts are ranked by units sold. For bus services enter one revenue transaction per trip, including registration and passenger count. Mark fuel purchases as Fuel expenses with matching registration.

Submit one closing per business per day in Zambia time. Use Close day, count physical cash and add notes. The closing locks financial entries and receipts. Owners can approve pending reports or return a day for correction. Resubmission replaces the previous closing. Missing means a past day with a transaction or stock receipt but no submission. Late means submitted after that calendar day. Select Daily for a specific day without activity. No automatic closing or external notifications are configured.

## Hosting on Render with Supabase

Use the Render Blueprint in render.yaml and a dedicated free Supabase PostgreSQL project. Check that both accounts show a zero price before provisioning. Free services may sleep or pause. No paid services are required by this configuration.

In Render, set DATABASE_URL to the Supabase Session pooler connection URI on port 5432. URL-encode any special characters in the password. Use a dedicated database role with permission to create the ledgerly schema, or pre-create that private schema with the role as owner. Keep it out of exposed API schemas. The app requires TLS and stores records in the ledgerly schema. Use session mode because connections configure a session search path.

Set OWNER_PASSWORD to a unique secret of 12–128 characters for the first start. Sign in as owner and change the password in the app. Remove the bootstrap value from Render after successful initialization. Restarting does not overwrite the owner password. Keep both secrets out of Git, chats and screenshots.

Render sets PORT and RENDER automatically. The app refuses to fall back to temporary SQLite storage on Render. The /healthz route checks HTTP availability. Verify the database by signing in. This is a fresh installation. Existing SQLite files are not migrated. For PostgreSQL, make encrypted backups with pg_dump of the ledgerly schema and test restoration separately.

## Cash and access controls

Use Reports → Daily → Close day. Enter the opening float and counted cash. Expected cash is opening cash plus cash revenue less cash expenses. Other payment methods and unclassified historical payments are excluded. Explain any difference before submitting. Older closings remain unchanged. This version reconciles one till per business per calendar day. It does not account for cash drops or transfers automatically.

Staff transactions dated before today in Zambia and staff expenses of K1,000 or more go to the owner. Change the threshold in Owner controls. Pending items do not affect totals and prevent closing until approved or rejected. The owner records transactions directly. Removal and rejection require a reason. The audit trail starts at installation and records successful sign-ins, browser information, business changes and approval decisions. Database administrators still control the database.

Use Two-step login to enter a setup key in a time-based authenticator app. Save the one-time recovery code privately. With your password, it disables the second factor and ends other sessions. To reset a staff password go to Staff access. The second factor stays enabled. An owner who forgets the password needs a trusted administrator with server access to run server.py init against the correct database.

Under Owner controls → Backups, download the current operational data plus audit history or a daily snapshot. Snapshots are in the same database, initially at installation and subsequently before the first business record change each active day. Seven are retained. Snapshots exclude audit history. All JSON copies exclude passwords, authenticator secrets and sessions. Store current exports encrypted off-site. To recover a trusted export offline, unset DATABASE_URL and RENDER and run the following in an isolated copy of this project.

    python recover.py export.json recovered.sqlite
    export LEDGER_DB="$PWD/recovered.sqlite"
    python server.py init
    python server.py

Recovery refuses to overwrite a file. Reset staff passwords and configure authenticators again. Hosted database disaster recovery requires a separate off-site copy. Test locally with python check_controls.py. The standalone demo retains the earlier functionality.

## Retail checkout

1. Select one business. As owner, open Inventory → Add product. Set the price, low stock threshold and a barcode or SKU. A product uses its name and reference to link to earlier receipts. Use a distinct SKU for each batch. Give each medicine batch its actual expiry date. For general businesses select Stock item or Service. Bus routes act as services with one fare per passenger.
2. Choose Receive for deliveries. Check opening quantities first to avoid entering the same stock twice. Enter supplier expenses separately. Stock on hand includes reserved units. Available stock subtracts unpaid reservations.
3. Open Point of sale. Search, use a keyboard scanner followed by Enter, or select Scan and allow camera access. Scanning on this page adds one item. Scan in Inventory to look up the item. The ZXing scanner runs locally. If camera access fails, type the SKU. The mobile basket is below the product list.
4. Checkout accepts cash, mobile money, card or bank. Confirm payment externally before recording it. Cash defaults to exact tender and calculates change. Ledgerly records each line in revenue and the closing on the payment date. Never re-enter a POS sale as a manual transaction.
5. Choose Invoice for unpaid orders. Enter a reference and due date. Avoid patient details. An invoice reserves units without recording revenue. Use Invoices & receipts → View / print → Collect payment for full settlement. Outstanding invoices stay reserved until paid or cancelled. Partial payments are unsupported. Reports show current invoice status for invoices issued in the selected period.
6. Print or save the document as PDF from the browser. Only owners can cancel with a reason. Paid sales can only be reversed when the original payment day is unlocked. Cancellation reverses all linked lines and releases units. Handle actual refunds separately. These are ordinary commercial documents and do not implement ZRA Smart Invoice fiscalization.

Run python check_shop.py and python check_controls.py from this directory for local regression checks. The signed-in interface requires the assets folder. The barcode reader bundles @zxing/browser 0.1.5 and @zxing/library with license notices in assets.

## Running each business

Select one business to manage its team, record shifts, set a monthly sales target or use its operations register. Assign roles in Team & pay. Existing staff keep their Staff access until changed. Viewer, Cashier, Manager and Accountant restrict actions. Business members can still see shared business data. Private pay records are for the owner and the individual employee.

Enter advances, salary payments and deductions as records of payments already made. Check statutory deductions independently. Dashboard profit is before separate payroll and tax adjustments. Use Accounts for supplier bills, settlement, manual valuations and tax records. No money is transferred and no statutory returns or ZRA invoices are submitted. Industry registers track work manually.

Alerts work while the app is open. Email and WhatsApp drafts share an alert count only and require manual sending. Insights provides local report search, a four-week trend with missing days counted as zero, and optional summaries on browsers with a ready built-in language model.

Install through the browser over HTTPS. Sign-in requires a connection. An already-open till can save eligible sales without customer details on this device during an outage. Review unposted sales before closing. Reconnect with the same account today to retry, and confirm receipts before re-entering anything. Clearing browser data loses pending drafts. Use trusted devices.

## Collections, branches and rewards

Collect payment defaults to the outstanding amount. Enter a smaller amount for an instalment. Receipts are allocated to invoice lines in order. Each payment enters revenue on its payment date. Stock remains reserved until settlement. Cancelling reverses all linked postings and requires every payment date to be unlocked. Check the customer's exact reference before printing a statement or issuing a reward.

In Operations, owners can customize receipt text, give separate business dashboards the same group name for monthly Insights, and enable stamps per branch. Each paid customer document earns one stamp, including historical ones. Ten stamps record one manual reward. Cancelled sales lose their stamp. Use distinct customer references. The owner handles delivery and stock separately.

Tickets reserve one seat by registration, travel date and departure time. Release only when the seat can be booked again. Trip reports use manually entered fares and costs. Warranty, return, compatibility and pharmacy checks are internal records. Keep clinical data outside Ledgerly.

Under Owner controls, Backups can restore a snapshot to a downloadable SQLite file. Store this unencrypted copy securely. Use a separate offline installation with LEDGER_DB pointing at the file and run python server.py init to create a local password. Reissue staff passwords locally as needed. Credentials and sessions are excluded. Live PostgreSQL data remains unchanged.

Owners can save reusable types under Businesses → Add business type or inside Add business. Custom types use General tools and support tracked stock and services.
