# Refactoring playbook: before/after patterns

Examples are illustrative, not drop-in patches. Adapt types, framework APIs, transaction semantics, and error contracts to the target project's declared versions. At least one complete test should cover each behavior changed.

## 1. Parameterized SQL

**Before**
```python
cursor.execute("SELECT * FROM products WHERE id = " + str(product_id))
```
**After**
```python
cursor.execute("SELECT id, name, price FROM products WHERE id = ?", (product_id,))
```
Use the driver's placeholder syntax and select only required fields.

## 2. Move domain orchestration out of a route

**Before**
```python
@app.post("/orders")
def create_order():
    payload = request.get_json()
    order = Order(user_id=payload["user_id"])
    db.session.add(order)
    db.session.commit()
    return jsonify(order.to_dict()), 201
```
**After**
```python
@orders_bp.post("/orders")
def create_order():
    payload = validate_order_payload(request.get_json())
    order = order_service.create(payload)
    return jsonify(order_view(order)), 201

# order_service.create enforces domain invariants and calls the repository/model.
```

## 3. Use a repository/model instead of route-level SQL

**Before**
```javascript
router.get('/users/:id', (req, res) => {
  db.get('SELECT * FROM users WHERE id = ?', [req.params.id], (err, row) => {
    if (err) return res.status(500).json({ error: 'failed' });
    res.json(row);
  });
});
```
**After**
```javascript
router.get('/users/:id', userController.getById);
// controller: const user = await userService.getById(req.params.id)
// repository: getById(id) performs the parameterized query and maps storage errors.
```

## 4. Make a multi-write use case atomic

**Before**
```python
db.session.add(order)
db.session.commit()
db.session.add(payment)
db.session.commit()
```
**After**
```python
try:
    with db.session.begin():
        order = orders.add(order_data)
        payments.add(payment_data(order))
except PersistenceError:
    # Transaction rolled back; map to the established error contract.
    raise CheckoutFailed()
```
Use the framework/driver's supported transaction API; never commit partial steps.

## 5. Exclude credentials from serialization

**Before**
```python
def to_dict(self):
    return {"id": self.id, "email": self.email, "password": self.password}
```
**After**
```python
def to_public_dict(self):
    return {"id": self.id, "email": self.email}
```
Keep password/hash access internal and use a dedicated response schema.

## 6. Replace plain/fast password hashing with a password KDF

**Before**
```python
self.password = hashlib.md5(password.encode()).hexdigest()
```
**After**
```python
from werkzeug.security import generate_password_hash, check_password_hash
self.password_hash = generate_password_hash(password)
# login: check_password_hash(user.password_hash, submitted_password)
```
Use an implementation appropriate to the framework and dependency versions. Plan a migration for existing hashes; do not silently invalidate accounts or log credentials.

**Password policy:** Require a minimum of 12 characters for every new password and password change, using the same validation rule across registration and account-update flows. Do not apply the new-password minimum to login or to transparent rehashing of a successfully verified legacy password. Add boundary tests that reject values below 12 and accept a value of 12. Never log or return passwords or password hashes; migrate existing hashes explicitly and non-destructively.

## 7. Replace query-per-row enrichment with a bounded join/eager load

**Before**
```python
for task in Task.query.all():
    task_data["user_name"] = User.query.get(task.user_id).name
```
**After**
```python
page = (Task.query.options(joinedload(Task.user))
        .order_by(Task.id).paginate(page=page_number, per_page=page_size))
for task in page.items:
    task_data["user_name"] = task.user.name if task.user else None
```
Use the ORM's API valid for the installed version and define stable pagination semantics.

## 8. Validate client input before conversion/use

**Before**
```javascript
const priority = parseInt(req.query.priority);
```
**After**
```javascript
const raw = req.query.priority;
const priority = raw === undefined ? undefined : Number(raw);
if (priority !== undefined && (!Number.isInteger(priority) || priority < 1 || priority > 5)) {
  return res.status(400).json({ error: 'Invalid priority' });
}
```
Preserve established error payloads if clients depend on them.

## 9. Extract configuration and fail safely

**Before**
```javascript
const paymentKey = 'live-key-in-source';
```
**After**
```javascript
const paymentKey = process.env.PAYMENT_GATEWAY_KEY;
if (!paymentKey) throw new Error('PAYMENT_GATEWAY_KEY is required');
```
Never print the value. Rotate a real exposed credential; environment variables alone do not remediate prior exposure.

## 10. Centralize error translation without hiding failures

**Before**
```python
try:
    do_work()
except:
    return jsonify({"ok": True}), 200
```
**After**
```python
try:
    result = service.perform()
except KnownValidationError as exc:
    return jsonify({"error": exc.public_message}), 400
except Exception:
    current_app.logger.exception("Request failed")
    return jsonify({"error": "Internal server error"}), 500
return jsonify(result), 200
```
Rollback transactional work before responding; do not leak stack traces or falsely report success.

## 11. Remove dead imports/state after repository-wide verification

**Before**
```python
import json
unused_cache = {}
```
**After**
```python
# Remove unused symbols only after checking all scoped references.
```
Do not delete an import that is used dynamically or by a framework convention.

## 12. Verify a deprecated API before replacing it

**Before**
```python
record = Model.query.get(record_id)
```
**After (only when verified for the installed ORM version)**
```python
record = db.session.get(Model, record_id)
```
Check the version's official changelog/migration guide, then test return/exception semantics and response compatibility. Do not label an API deprecated based on memory or current latest docs alone.
