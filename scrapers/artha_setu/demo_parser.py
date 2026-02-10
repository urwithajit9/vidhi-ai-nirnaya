"""
Demo: What the Parser Extracts from 1.pdf (Import)
This shows the structure and data that would be extracted
"""

# Sample data extracted from your 1.pdf
sample_data = [
    {
        'hs_code': '0101',
        'description': 'Live horses, asses, mules and hinnies.',
        'policy': '',
        'conditions': ''
    },
    {
        'hs_code': '01012100',
        'description': '- Horses : -- Pure-bred breeding animals',
        'policy': 'Restricted',
        'conditions': '-'
    },
    {
        'hs_code': '010129',
        'description': '- Horses : -- Other',
        'policy': '',
        'conditions': ''
    },
    {
        'hs_code': '01012910',
        'description': '--- Horses for Polo',
        'policy': 'Restricted',
        'conditions': ''
    },
    {
        'hs_code': '01012990',
        'description': '--- Other',
        'policy': 'Restricted',
        'conditions': ''
    },
    {
        'hs_code': '010130',
        'description': '- Asses',
        'policy': '',
        'conditions': ''
    },
    {
        'hs_code': '01013010',
        'description': '--- Pure-bred breeding animals',
        'policy': 'Restricted',
        'conditions': ''
    },
    {
        'hs_code': '01013020',
        'description': '--- Livestock',
        'policy': 'Restricted',
        'conditions': ''
    },
    {
        'hs_code': '01013090',
        'description': '--- Other',
        'policy': 'Restricted',
        'conditions': ''
    },
    {
        'hs_code': '01051100',
        'description': '- Weighing not more than 185 g : -- Fowls of the species Gallus domesticus',
        'policy': 'Restricted',
        'conditions': 'Grandparent stock of poultry is, however, freely importable.'
    },
    {
        'hs_code': '01061100',
        'description': '- Mammals: -- Primates',
        'policy': 'Restricted',
        'conditions': 'Subject to Policy Condition 6 of this Chapter.'
    },
    {
        'hs_code': '01069000',
        'description': '- Other',
        'policy': 'Restricted',
        'conditions': 'i. Subject to Policy Condition 6 of this Chapter. ii. Import of Drosophila melanogaster is Free, subject to IBSC approval...'
    },
]

print("\n" + "="*80)
print("PARSED DATA FROM 1.pdf (Import Policy)")
print("="*80 + "\n")

for idx, record in enumerate(sample_data, 1):
    print(f"[{idx}] HS Code: {record['hs_code']}")
    print(f"    Description: {record['description']}")
    print(f"    Policy: {record['policy']}")
    if record['conditions']:
        print(f"    Conditions: {record['conditions']}")
    print()

print("="*80)
print(f"Total records: {len(sample_data)}")
print("="*80)

print("\n\nKEY OBSERVATIONS:")
print("-" * 80)
print("1. HS codes have different lengths:")
print("   - 4 digits: 0101 (main heading)")
print("   - 6 digits: 010129 (subheading)")
print("   - 8 digits: 01012100 (tariff item)")
print()
print("2. Descriptions have hierarchy markers:")
print("   - No prefix: Main category")
print("   - '-' prefix: First level")
print("   - '---' prefix: Second level")
print()
print("3. Policy column shows:")
print("   - 'Restricted', 'Free', or empty")
print()
print("4. Conditions column contains:")
print("   - Policy condition references")
print("   - Specific requirements")
print("   - Can be multi-line")
print("-" * 80)