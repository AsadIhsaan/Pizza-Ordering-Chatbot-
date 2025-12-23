from main import ChatBot

# Mock KB data to ensure deterministic tests
MOCK_KB = {
    "restaurant_name": "Test Pizza",
    "pizzas": {
        "margherita": {"sizes": {"small": 8, "medium": 10, "large": 12}},
        "pepperoni": {"sizes": {"small": 9, "medium": 12, "large": 15}}
    },
    "toppings": {
        "cheese": 2,
        "mushrooms": 1.5
    },
    "tax_rate": 0.08
}

def test_billing():
    bot = ChatBot()
    bot.kb = MOCK_KB
    
    # Scenario 1: 2 Medium Margherita with Cheese
    # Price: (10 + 2) * 2 = 24
    item1 = {
        "pizza": "margherita",
        "size": "medium",
        "quantity": 2,
        "toppings": ["cheese"]
    }
    
    # Scenario 2: 1 Small Pepperoni (no toppings)
    # Price: (9 + 0) * 1 = 9
    item2 = {
        "pizza": "pepperoni",
        "size": "small",
        "quantity": 1,
        "toppings": []
    }
    
    order = [item1, item2]
    
    # Expected Calculations
    subtotal = 24 + 9 # 33
    tax = 33 * 0.08 # 2.64
    total = 33 + 2.64 # 35.64
    
    print(f"Expected Subtotal: {subtotal}")
    print(f"Expected Tax: {tax}")
    print(f"Expected Total: {total}")
    
    # Run Bot Calculation
    bill_output = bot.generate_bill(order)
    print("\nBot Output:")
    print(bill_output)
    
    # Verify strings in output
    if f"${subtotal:.2f}" in bill_output:
        print("\n[PASS] Subtotal matches")
    else:
        print("\n[FAIL] Subtotal mismatch")
        
    if f"${tax:.2f}" in bill_output:
        print("[PASS] Tax matches")
    else:
        print("[FAIL] Tax mismatch")
        
    if f"${total:.2f}" in bill_output:
        print("[PASS] Total matches")
    else:
        print("[FAIL] Total mismatch")

if __name__ == "__main__":
    test_billing()
