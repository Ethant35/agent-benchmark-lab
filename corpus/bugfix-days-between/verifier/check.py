from support import *
import random
from datetime import date, timedelta
rng = random.Random(42)
cases = [('2026-01-01', '2026-01-01'), ('2024-02-28', '2024-03-01'), ('2023-02-28', '2023-03-01'),
         ('2026-12-31', '2027-01-01'), ('2026-05-02', '2026-05-01'), ('1999-12-31', '2000-12-31')]
for _ in range(50):
    s = date(2000, 1, 1) + timedelta(days=rng.randint(0, 12000))
    cases.append((s.isoformat(), (s + timedelta(days=rng.randint(-40, 900))).isoformat()))
expected = [max(0, (date.fromisoformat(e) - date.fromisoformat(s)).days + 1) for s, e in cases]
equal(call_many('dates.py', 'days_between', [list(c) for c in cases]), expected)
for (s, e), n in list(zip(cases, expected))[:5]:
    assert stdout(['python', 'dates.py', s, e]).strip() == str(n)

print('PASS: version 2.0 contract verified')
