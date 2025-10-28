
import streamlit as st
import pymongo
import bcrypt
import random
import base64
import qrcode
from io import BytesIO
import datetime
import pandas as pd
import cv2
import numpy as np
from PIL import Image

client = pymongo.MongoClient("mongodb://localhost:27017")
db = client["MONGO_BANK"]
accounts = db["accounts_detail"]
transactions = db["transactions"]

def get_base64_image(image_path):
    try:
        with open(image_path, "rb") as img_file:
            return base64.b64encode(img_file.read()).decode()
    except FileNotFoundError:
        return None

img_base64 = get_base64_image("background.png")


st.set_page_config(page_title="MONGO BANK ATM", page_icon="🏦", layout="centered")
if img_base64:
    st.markdown(f"""
        <style>
            .stApp {{
                background-image: url("data:image/png;base64,{img_base64}");
                background-size: cover;
                background-position: center;
                background-repeat: no-repeat;
                color: #ffffff;
            }}
            .stTextInput > div > input,
            .stNumberInput > div > input,
            .stPasswordInput > div > input,
            .stTextArea > div > textarea {{
                background-color: rgba(0, 0, 0, 0.6);
                color: #ffffff;
                border-radius: 8px;
                padding: 5px;
            }}
            .stButton > button {{
                background-color: #00bfa5;
                color: white;
                border-radius: 8px;
                font-weight: bold;
            }}
            h1, h2, h3 {{
                color: #00bfa5;
                text-align: center;
            }}
        </style>
    """, unsafe_allow_html=True)
else:
    st.markdown("<style>h1, h2, h3 { color: #00bfa5; text-align:center; }</style>", unsafe_allow_html=True)

st.title("🏦 MONGO BANK ATM")

if "account" not in st.session_state:
    st.session_state.account = None
if "withdraw_done" not in st.session_state:
    st.session_state.withdraw_done = False


def refresh_session_account():
    """Reload the session account document from DB to keep it fresh."""
    if st.session_state.account:
        st.session_state.account = accounts.find_one({"_id": st.session_state.account["_id"]})

def verify_pin_and_migrate(user_doc, entered_pin):
    """
    Check entered_pin against user_doc which may have:
      - 'card_pin_no' (bcrypt hash or plain)
      - legacy 'pin' (plain or hashed)
    If plain matches, migrate to bcrypt and update DB.
    Returns (True/False, updated_user_doc)
    """
    try:
      
        def _to_str(x):
            if isinstance(x, bytes):
                return x.decode('utf-8')
            return str(x)

       
        if "card_pin_no" in user_doc and user_doc["card_pin_no"] is not None:
            stored = _to_str(user_doc["card_pin_no"])
            
            if stored.startswith("$2"):
                try:
                    if bcrypt.checkpw(entered_pin.encode('utf-8'), stored.encode('utf-8')):
                        return True, user_doc
                except Exception:
                    pass
            
            if stored == entered_pin:
                
                new_hash = bcrypt.hashpw(entered_pin.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')
                accounts.update_one({"_id": user_doc["_id"]}, {"$set": {"card_pin_no": new_hash}})
                user_doc["card_pin_no"] = new_hash
                return True, accounts.find_one({"_id": user_doc["_id"]})

        if "pin" in user_doc and user_doc["pin"] is not None:
            stored = _to_str(user_doc["pin"])
            if stored.startswith("$2"):
                try:
                    if bcrypt.checkpw(entered_pin.encode('utf-8'), stored.encode('utf-8')):
                        
                        new_hash = bcrypt.hashpw(entered_pin.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')
                        accounts.update_one({"_id": user_doc["_id"]}, {"$set": {"card_pin_no": new_hash}, "$unset": {"pin": ""}})
                        user_doc = accounts.find_one({"_id": user_doc["_id"]})
                        return True, user_doc
                except Exception:
                    pass
            if stored == entered_pin:
                new_hash = bcrypt.hashpw(entered_pin.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')
                accounts.update_one({"_id": user_doc["_id"]}, {"$set": {"card_pin_no": new_hash}, "$unset": {"pin": ""}})
                user_doc = accounts.find_one({"_id": user_doc["_id"]})
                return True, user_doc

        return False, user_doc
    except Exception as e:
        return False, user_doc
def create_account():
    st.subheader("📝 Create New Account")
    name = st.text_input("Name", key="create_name")
    dob = st.text_input("Date of Birth (YYYY-MM-DD)", key="create_dob")
    gender = st.selectbox("Gender", ["Male", "Female", "Other"], key="create_gender")
    age = st.number_input("Age", min_value=1, key="create_age")
    blood = st.text_input("Blood Group", key="create_blood")
    address = st.text_area("Address", key="create_address")
    acc_type = st.selectbox("Account Type", ["Savings", "Current"], key="create_acctype")
    aadhar = st.text_input("Aadhar Number (12 digits)", key="create_aadhar")
    phone = st.text_input("Phone Number (10 digits)", key="create_phone")
    pin = st.text_input("Set Card PIN (4 digits)", type="password", key="create_pin")
    upi = st.text_input("UPI ID (optional)", key="create_upi")
    fund = st.number_input("Initial Deposit", min_value=0.0, key="create_fund")

    if st.button("Create Account", key="create_account_btn"):
        # Basic validation
        if not name:
            st.error("Please enter Name.")
            return
        if not pin or not pin.isdigit() or len(pin) != 4:
            st.error("PIN must be exactly 4 digits.")
            return
        if aadhar and (not aadhar.isdigit() or len(aadhar) != 12):
            st.error("Aadhar must be 12 digits.")
            return
        if phone and (not phone.isdigit() or len(phone) != 10):
            st.error("Phone must be 10 digits.")
            return

        acc_no = random.randint(100000, 999999)
        while accounts.find_one({"$or": [{"account_number": acc_no}, {"acc_no": acc_no}] }):
            acc_no = random.randint(100000, 999999)
        hashed_pin = bcrypt.hashpw(pin.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')
        account = {
            "account_number": acc_no,
            "name": name,
            "date_of_birth": dob,
            "gender": gender,
            "age": age,
            "blood_group": blood,
            "address": address,
            "account_type": acc_type,
            "aadhar_no": aadhar,
            "phone_number": phone,
            "card_pin_no": hashed_pin,
            "balance": float(fund),
            "upi": upi
        }
        accounts.insert_one(account)
        st.success(f"✅ Account created! Your account number is {acc_no}")
        st.info("Keep your account number and PIN safe. PIN is stored securely (hashed).")

def login():
    st.subheader("🔐 Login to Existing Account")
    acc_no = st.text_input("Account Number", key="login_acc_no")
    pin = st.text_input("Card PIN", type="password", key="login_pin")

    if st.button("Login", key="login_btn"):
        if not acc_no or not pin:
            st.error("Please enter both Account Number and PIN.")
            return
        if not acc_no.isdigit():
            st.error("Account number must be numeric.")
            return
        try:
            acc_no_int = int(acc_no)
            user = accounts.find_one({
                "$or": [
                    {"account_number": acc_no_int},
                    {"acc_no": acc_no_int}
                ]
            })
            if not user:
                st.error("❌ Account not found.")
                return

            ok, updated_user = verify_pin_and_migrate(user, pin)
            if ok:
                st.session_state.account = accounts.find_one({"_id": updated_user["_id"]})
                st.session_state.withdraw_done = False
                st.success(f"✅ Welcome {st.session_state.account['name']}!")
            else:
                st.error("❌ Invalid PIN. Please try again.")
        except Exception as e:
            st.error("❌ Login failed due to invalid input or server issue.")

def deposit():
    st.subheader("💰 Deposit Funds")
    amount = st.number_input("Enter amount to deposit", min_value=1.0, key="deposit_amount")
    if st.button("Deposit", key="deposit_btn"):
        if amount <= 0:
            st.error("Invalid amount.")
            return
        user = st.session_state.account
        accounts.update_one({"_id": user["_id"]}, {"$inc": {"balance": float(amount)}})
        transactions.insert_one({
            "to": user["account_number"],
            "amount": float(amount),
            "type": "Deposit",
            "date": datetime.datetime.now()
        })
        refresh_session_account()
        st.success("✅ Deposit successful. Balance updated.")

def deposit_via_qr():
    st.subheader("📲 Deposit via UPI QR Code")
    sender_upi = st.text_input("Sender's UPI ID", key="sender_upi")
    amount = st.number_input("Amount to Receive", min_value=1.0, key="qr_deposit_amount")
    note = st.text_input("Note (optional)", value="Deposit to MONGO BANK", key="qr_deposit_note")
    confirm_pin = st.text_input("Confirm Your PIN", type="password", key="qr_deposit_pin")

    if st.button("Generate QR", key="qr_gen_btn"):
        user = st.session_state.account
        ok, _ = verify_pin_and_migrate(user, confirm_pin)
        if not ok:
            st.error("❌ Incorrect PIN")
            return
        upi_url = f"upi://pay?pa={user.get('upi','')}&pn={user.get('name','')}&am={amount}&cu=INR&tn={note}"
        qr = qrcode.make(upi_url)
        buf = BytesIO()
        qr.save(buf)
        st.image(buf.getvalue(), caption="Scan to Pay", use_column_width=True)
        st.info("Ask the sender to scan this QR using any UPI app to complete the payment.")
        if st.button("Confirm Payment Received", key="confirm_received_btn"):
            accounts.update_one({"_id": user["_id"]}, {"$inc": {"balance": float(amount)}})
            transactions.insert_one({
                "to": user["account_number"],
                "from_upi": sender_upi,
                "amount": float(amount),
                "note": note,
                "date": datetime.datetime.now(),
                "type": "Deposit via QR"
            })
            refresh_session_account()
            st.success("✅ Deposit confirmed and balance updated.")

def withdraw():
    st.subheader("💸 Withdraw Funds")
    amount = st.number_input("Enter amount to withdraw", min_value=1.0, key="withdraw_amount")
    if st.button("Withdraw", key="withdraw_btn"):
        if st.session_state.withdraw_done:
            st.warning("You've already done a withdrawal in this session. Reload or logout to allow another.")
            return
        user = st.session_state.account
        if amount <= 0:
            st.error("Invalid amount.")
            return
        if amount <= user.get("balance", 0):
            accounts.update_one({"_id": user["_id"]}, {"$inc": {"balance": -float(amount)}})
            transactions.insert_one({
                "from": user["account_number"],
                "amount": float(amount),
                "type": "Withdraw",
                "date": datetime.datetime.now()
            })
            st.session_state.withdraw_done = True
            refresh_session_account()
            st.success("✅ Withdrawal successful. Collect your cash (simulation).")
        else:
            st.error("❌ Insufficient balance")

def online_transfer():
    st.subheader("🔁 Online Transfer")
    recipient_upi = st.text_input("Recipient UPI ID", key="transfer_recipient_upi")
    amount = st.number_input("Amount to Transfer", min_value=1.0, key="transfer_amount")
    note = st.text_input("Note (optional)", key="transfer_note")
    pin = st.text_input("Confirm Your PIN", type="password", key="transfer_pin")

    if st.button("Send", key="transfer_send_btn"):
        sender = st.session_state.account
        ok, _ = verify_pin_and_migrate(sender, pin)
        if not ok:
            st.error("❌ Incorrect PIN")
            return
        recipient = accounts.find_one({"upi": recipient_upi})
        if not recipient:
            st.error("❌ Recipient not found with that UPI")
            return
        if recipient["account_number"] == sender["account_number"]:
            st.error("❌ Cannot transfer to same account")
            return
        if sender.get("balance", 0) >= float(amount):
            accounts.update_one({"_id": sender["_id"]}, {"$inc": {"balance": -float(amount)}})
            accounts.update_one({"_id": recipient["_id"]}, {"$inc": {"balance": float(amount)}})
            transactions.insert_one({
                "from": sender["account_number"],
                "to": recipient["account_number"],
                "amount": float(amount),
                "note": note,
                "date": datetime.datetime.now(),
                "type": "Online Transfer"
            })
            refresh_session_account()
            st.success("✅ Transfer successful")
        else:
            st.error("❌ Insufficient balance")

def qr_generate():
    st.subheader("📲 Generate Your Account QR Code")
    user = st.session_state.account
    qr = qrcode.make(str(user["account_number"]))
    buf = BytesIO()
    qr.save(buf)
    st.image(buf.getvalue(), caption=f"Scan to Pay {user['name']}", use_column_width=True)
    st.info("Share this QR code to receive money directly (account number encoded).")

def qr_transaction():
    st.subheader("📷 QR Code Transaction (Scan -> Pay)")
    qr_image = st.camera_input("Scan QR Code", key="qr_scan_input")
    if qr_image is not None:
        image = Image.open(qr_image)
        img = cv2.cvtColor(np.array(image), cv2.COLOR_RGB2BGR)
        detector = cv2.QRCodeDetector()
        data, bbox, _ = detector.detectAndDecode(img)
        if data:
            st.success(f"✅ QR Scanned: {data}")
            try:
                receiver_acc = int(data)
                receiver = accounts.find_one({"$or": [{"account_number": receiver_acc}, {"acc_no": receiver_acc}]})
                if receiver:
                    st.info(f"💳 Receiver: {receiver['name']} (Acc: {receiver.get('account_number', receiver.get('acc_no'))})")
                    amount = st.number_input("Amount to Transfer", min_value=1.0, key="qr_pay_amount")
                    pin = st.text_input("Your PIN", type="password", key="qr_pay_pin")
                    if st.button("Pay", key="qr_pay_btn"):
                        sender = st.session_state.account
                        ok, _ = verify_pin_and_migrate(sender, pin)
                        if not ok:
                            st.error("❌ Incorrect PIN")
                            return
                        if sender.get("balance",0) >= float(amount):
                            accounts.update_one({"_id": sender["_id"]}, {"$inc": {"balance": -float(amount)}})
                            accounts.update_one({"_id": receiver["_id"]}, {"$inc": {"balance": float(amount)}})
                            transactions.insert_one({
                                "from": sender["account_number"],
                                "to": receiver["account_number"],
                                "amount": float(amount),
                                "date": datetime.datetime.now(),
                                "type": "QR Payment"
                            })
                            refresh_session_account()
                            st.success("✅ Payment successful")
                        else:
                            st.error("❌ Insufficient balance")
                else:
                    st.error("❌ Receiver not found in DB")
            except ValueError:
                st.warning("⚠️ QR does not contain a valid account number")
        else:
            st.error("❌ No QR detected in the image")

if st.session_state.account:
    refresh_session_account()
    st.markdown(f"### 👤 Logged in as: {st.session_state.account['name']}")
    st.markdown(f"**💳 Account Number:** {st.session_state.account['account_number']}")
    st.markdown(f"**💰 Balance:** ₹{st.session_state.account['balance']:.2f}")

    option = st.selectbox("Choose Action", [
        "Deposit", "Deposit via QR", "Withdraw", "Online Transfer",
        "Generate QR", "Pay via QR", "View Transactions", "Logout"
    ], key="main_action")

    if option == "Deposit":
        deposit()
    elif option == "Deposit via QR":
        deposit_via_qr()
    elif option == "Withdraw":
        withdraw()
    elif option == "Online Transfer":
        online_transfer()
    elif option == "Generate QR":
        qr_generate()
    elif option == "Pay via QR":
        qr_transaction()
    elif option == "View Transactions":
        st.subheader("📜 Transaction History")
        txns = list(transactions.find({
            "$or": [
                {"from": st.session_state.account["account_number"]},
                {"to": st.session_state.account["account_number"]}
            ]
        }).sort("date", -1))
        if txns:
            df = pd.DataFrame(txns)
            if "date" in df.columns:
                df["date"] = pd.to_datetime(df["date"]).dt.strftime("%Y-%m-%d %H:%M:%S")
            if "_id" in df.columns:
                df = df.drop(columns=["_id"])
            st.dataframe(df)
        else:
            st.info("No transactions yet.")
    elif option == "Logout":
        st.session_state.account = None
        st.session_state.withdraw_done = False
        st.success("👋 Logged out")
else:
    action = st.radio("Select an option", ["Login", "Create Account"], key="start_action")
    if action == "Login":
        login()
    else:
        create_account()
