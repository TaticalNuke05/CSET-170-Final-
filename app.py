from flask import Flask, render_template, request, redirect, url_for, flash
from flask_login import LoginManager, login_user, logout_user, login_required, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from models import db, User, BankAccount, Transaction, make_account_number

app = Flask(__name__)
app.config["SECRET_KEY"] = "secret123"
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///bank.db"

db.init_app(app)

login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = "login"

@login_manager.user_loader
def load_user(uid):
    return User.query.get(int(uid))

@app.before_request
def setup():
    if not hasattr(app, "setup_done"):
        db.create_all()

        admin = User.query.filter_by(is_admin=True).first()
        if not admin:
            admin = User(
                username="admin",
                first_name="Admin",
                last_name="User",
                ssn="0000",
                address="Admin Street",
                phone="000",
                password_hash=generate_password_hash("admin123"),
                is_admin=True,
                is_approved=True
            )
            db.session.add(admin)
            db.session.commit()

        app.setup_done = True

@app.route("/")
def home():
    return redirect(url_for("login"))

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        data = request.form
        user = User(
            username=data["username"],
            first_name=data["first_name"],
            last_name=data["last_name"],
            ssn=data["ssn"],
            address=data["address"],
            phone=data["phone"],
            password_hash=generate_password_hash(data["password"]),
            is_admin=False,
            is_approved=False
        )
        db.session.add(user)
        db.session.commit()
        flash("Account request sent. Wait for admin approval.")
        return redirect(url_for("login"))
    return render_template("register.html")

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        user = User.query.filter_by(username=request.form["username"]).first()
        if user and check_password_hash(user.password_hash, request.form["password"]):
            if not user.is_admin and not user.is_approved:
                flash("Your account is not approved yet.")
                return redirect(url_for("login"))
            login_user(user)
            return redirect(url_for("dashboard"))
        flash("Wrong username or password.")
    return render_template("login.html")

@app.route("/logout")
def logout():
    logout_user()
    return redirect(url_for("login"))

@app.route("/dashboard")
@login_required
def dashboard():
    if current_user.is_admin:
        return redirect(url_for("pending"))
    account = current_user.account
    return render_template("dashboard.html", user=current_user, account=account)

@app.route("/admin/pending")
@login_required
def pending():
    if not current_user.is_admin:
        return "Not allowed"
    users = User.query.filter_by(is_approved=False, is_admin=False).all()
    return render_template("pending_users.html", users=users)

@app.route("/admin/approve/<int:uid>")
@login_required
def approve(uid):
    if not current_user.is_admin:
        return "Not allowed"
    user = User.query.get(uid)
    user.is_approved = True
    acct = BankAccount(
        user=user,
        account_number=make_account_number(),
        balance=0.0
    )
    db.session.add(acct)
    db.session.commit()
    return redirect(url_for("pending"))

@app.route("/add_money", methods=["GET", "POST"])
@login_required
def add_money():
    if request.method == "POST":
        amount = float(request.form["amount"])
        acct = current_user.account
        acct.balance += amount
        tx = Transaction(
            amount=amount,
            type="credit",
            description="Money added",
            account_id=acct.id
        )
        db.session.add(tx)
        db.session.commit()
        flash("Money added.")
        return redirect(url_for("dashboard"))
    return render_template("add_money.html")

@app.route("/transfer", methods=["GET", "POST"])
@login_required
def transfer():
    if request.method == "POST":
        amount = float(request.form["amount"])
        target = request.form["account_number"]
        sender = current_user.account
        receiver = BankAccount.query.filter_by(account_number=target).first()

        if not receiver:
            flash("Account not found.")
            return redirect(url_for("transfer"))

        if sender.balance < amount:
            flash("Not enough money.")
            return redirect(url_for("transfer"))

        sender.balance -= amount
        receiver.balance += amount

        tx1 = Transaction(amount=amount, type="debit",
                          description="Sent money", account_id=sender.id,
                          counterparty=target)
        tx2 = Transaction(amount=amount, type="credit",
                          description="Received money", account_id=receiver.id,
                          counterparty=sender.account_number)

        db.session.add(tx1)
        db.session.add(tx2)
        db.session.commit()

        flash("Transfer complete.")
        return redirect(url_for("dashboard"))

    return render_template("transfer.html")

@app.route("/statement")
@login_required
def statement():
    acct = current_user.account
    if acct is None:
        flash("You do not have a bank account yet.")
        return redirect(url_for("dashboard"))
    txs = Transaction.query.filter_by(account_id=acct.id).all()
    return render_template("statement.html", txs=txs)

if __name__ == "__main__":
    app.run(debug=True)