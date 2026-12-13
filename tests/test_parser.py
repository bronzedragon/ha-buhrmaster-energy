import unittest
from decimal import Decimal
from datetime import date
from custom_components.buhrmaster_energy.parser import parse_account_summary, parse_delivery_summary, PortalParseError

# Synthetic values and minimal markup derived from observed page structures.
SUMMARY = '''<div class="page-content"><h1>Account Summary</h1>
<div class="card-body"><h2>Account Balance</h2><h2>$-120.50</h2><br><label>As of:</label> 12/12/2026<br></div>
<div class="card-body"><h2>Last Payment</h2><h2>$50.00</h2><br><label>Paid on:</label> 12/01/2026<br></div>
<div class="card-body"><h2>Budget Billing</h2>You are not currently enrolled in a Budget Plan.</div></div>'''
DELIVERY = '<div class="page-content"><h1>Delivery</h1>' + ''.join(
    f'<div class="row mb-2"><div class="col-sm-4 fw-bold">{k}:</div><div class="col-sm-8">{v}</div></div>'
    for k,v in [('Tank Size','500 gallons'), ('Fuel Type','Propane - Example'), ('Delivery Type','Automatic'),
                ('Last Delivery Date','09/29/2026'), ('Last Delivery Amount','125.5 gallons')]) + '</div>'

class Tests(unittest.TestCase):
    def test_summary(self):
        s = parse_account_summary(SUMMARY)
        self.assertEqual(s.balance, Decimal('-120.50'))
        self.assertEqual(s.balance_date, date(2026,12,12))
        self.assertEqual(s.last_payment_amount, Decimal('50.00'))
        self.assertEqual(s.last_payment_date, date(2026,12,1))
        self.assertIs(s.budget_billing, False)
    def test_delivery(self):
        d = parse_delivery_summary(DELIVERY)
        self.assertEqual(d.tank_capacity_gal, Decimal('500'))
        self.assertEqual(d.last_delivery_volume_gal, Decimal('125.5'))
        self.assertEqual(d.last_delivery_date, date(2026,9,29))
        self.assertEqual(d.delivery_type, 'Automatic')
        self.assertEqual(d.fuel_type, 'Propane')
        self.assertEqual(d.fuel_depot, 'Example')

    def test_fuel_type_and_depot(self):
        for raw, fuel, depot in [
            ('Propane - Saratoga', 'Propane', 'Saratoga'),
            ('Heating Oil - Scotia', 'Heating Oil', 'Scotia'),
            ('Propane-Saratoga', 'Propane', 'Saratoga'),
            ('  Propane  -  Saratoga  ', 'Propane', 'Saratoga'),
            ('Propane - North-East', 'Propane', 'North-East'),
            ('Propane', 'Propane', None),
            ('Propane - ', 'Propane', None),
            ('Propane - N/A', 'Propane', None),
        ]:
            with self.subTest(raw=raw):
                d = parse_delivery_summary(DELIVERY.replace('Propane - Example', raw))
                self.assertEqual(d.fuel_type, fuel)
                self.assertEqual(d.fuel_depot, depot)
    def test_login_page(self):
        with self.assertRaises(PortalParseError):
            parse_account_summary('<h1>My Account</h1>')
    def test_missing_field(self):
        with self.assertRaises(PortalParseError):
            parse_delivery_summary(DELIVERY.replace('Tank Size:', 'Unknown:'))
    def test_unknown_budget(self):
        self.assertIsNone(parse_account_summary(SUMMARY.replace('not currently enrolled','different wording')).budget_billing)
    def test_missing_delivery(self):
        d = parse_delivery_summary(DELIVERY.replace('09/29/2026','N/A').replace('125.5 gallons','N/A'))
        self.assertIsNone(d.last_delivery_date)
        self.assertIsNone(d.last_delivery_volume_gal)

if __name__ == '__main__':
    unittest.main()
