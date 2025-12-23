from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel
from typing import List, Dict, Optional
import uvicorn
from fastapi.middleware.cors import CORSMiddleware
import re

app = FastAPI()

# Mount static files
app.mount("/static", StaticFiles(directory="."), name="static")

# Enable CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# --- Knowledge Base Parsing ---
def load_knowledge_base(filepath: str = "knowledge_base.txt") -> Dict:
    data = {
        "restaurant_name": "Pizza Bot",
        "pizzas": {},
        "toppings": {},
        "tax_rate": 0.0
    }
    
    try:
        with open(filepath, "r") as f:
            lines = f.readlines()
            
        current_section = None
        current_pizza = None
        
        for line in lines:
            line = line.strip()
            if not line:
                continue
                
            if line.startswith("Restaurant Name:"):
                data["restaurant_name"] = line.split(":")[1].strip()
            elif line.startswith("Menu:"):
                current_section = "menu"
            elif line.startswith("Extra Toppings:"):
                current_section = "toppings"
            elif line.startswith("Tax:"):
                current_section = "tax"
            
            elif current_section == "menu":
                if line.startswith("-"):
                    # Size and Price
                    parts = line.replace("-", "").strip().split(":")
                    size = parts[0].strip().lower()
                    price = float(parts[1].replace("$", "").strip())
                    if current_pizza:
                        data["pizzas"][current_pizza]["sizes"][size] = price
                else:
                    # Pizza Name
                    current_pizza = line.lower().replace(" pizza", "")
                    data["pizzas"][current_pizza] = {"sizes": {}}
                    
            elif current_section == "toppings":
                if line.startswith("-"):
                    parts = line.replace("-", "").strip().split(":")
                    topping = parts[0].strip().lower()
                    price = float(parts[1].replace("$", "").strip())
                    data["toppings"][topping] = price
                    
            elif current_section == "tax":
                if line.startswith("-"):
                    # Extract percentage
                    match = re.search(r"(\d+(\.\d+)?)%", line)
                    if match:
                        data["tax_rate"] = float(match.group(1)) / 100.0
                        
        return data
    except Exception as e:
        print(f"Error loading knowledge base: {e}")
        # Fallback data
        return {
            "restaurant_name": "Pizza Bot",
            "pizzas": {"margherita": {"sizes": {"small": 10}}},
            "toppings": {},
            "tax_rate": 0.08
        }

KB = load_knowledge_base()

# --- Data Models ---
class ChatRequest(BaseModel):
    message: str
    session_id: str = "default"

class ChatResponse(BaseModel):
    response: str

# --- Session Management ---
sessions: Dict[str, Dict] = {}

class ChatBot:
    def __init__(self):
        self.kb = KB
        
    def get_session(self, session_id: str) -> Dict:
        if session_id not in sessions:
            sessions[session_id] = {
                "order": [], # List of {pizza, size, quantity, toppings, price_per_unit}
                "current_item": None, # {pizza, size, quantity, toppings}
                "state": "IDLE", # IDLE, ASK_SIZE, ASK_QUANTITY, ASK_TOPPINGS, CONFIRM_CHECKOUT
                "last_interaction": ""
            }
        return sessions[session_id]

    def format_menu(self) -> str:
        menu = f"Welcome to <b>{self.kb['restaurant_name']}</b>! Here is our menu:<br><br>"
        
        menu += "<b>Pizzas:</b><br>"
        for pizza, details in self.kb["pizzas"].items():
            prices = ", ".join([f"{s.title()}: ${p}" for s, p in details["sizes"].items()])
            menu += f"- {pizza.title()} ({prices})<br>"
            
        menu += "<br><b>Extra Toppings:</b><br>"
        for topping, price in self.kb["toppings"].items():
            menu += f"- {topping.title()}: ${price}<br>"
            
        menu += f"<br>Tax: {int(self.kb['tax_rate']*100)}%<br>"
        menu += "<br>Please let me know what you would like to order."
        return menu

    def calculate_item_price(self, item) -> float:
        pizza_name = item["pizza"]
        size = item["size"]
        base_price = self.kb["pizzas"].get(pizza_name, {}).get("sizes", {}).get(size, 0)
        
        toppings_price = 0
        for t in item["toppings"]:
            toppings_price += self.kb["toppings"].get(t, 0)
            
        return (base_price + toppings_price) * item["quantity"]

    def generate_bill(self, order) -> str:
        if not order:
            return "Your order is currently empty."
            
        bill = "Here is your bill:<br><br>"
        subtotal = 0
        
        for i, item in enumerate(order):
            item_total = self.calculate_item_price(item)
            subtotal += item_total
            
            toppings = f" + {', '.join([t.title() for t in item['toppings']])}" if item['toppings'] else ""
            bill += f"{i+1}. {item['quantity']}x {item['size'].title()} {item['pizza'].title()}{toppings} - ${item_total:.2f}<br>"
            
        tax = subtotal * self.kb["tax_rate"]
        total = subtotal + tax
        
        bill += f"<br>Subtotal: ${subtotal:.2f}"
        bill += f"<br>Tax ({int(self.kb['tax_rate']*100)}%): ${tax:.2f}"
        bill += f"<br><b>Total: ${total:.2f}</b>"
        return bill

    def process_message(self, message: str, session_id: str) -> str:
        session = self.get_session(session_id)
        msg = message.lower().strip()
        
        # Global Commands
        if "menu" in msg:
            session["state"] = "IDLE"
            session["current_item"] = None
            return self.format_menu()
            
        if "reset" in msg or "start over" in msg:
            sessions[session_id] = {
                "order": [],
                "current_item": None,
                "state": "IDLE",
                "last_interaction": ""
            }
            return "I have reset the session. How may I assist you?"

        # Checkout Flow
        if any(x in msg for x in ["bill", "check", "checkout", "done", "finish", "that's all"]):
            if not session["order"]:
                return "You have not placed an order yet. Would you like to see the menu?"
            
            bill = self.generate_bill(session["order"])
            session["state"] = "CONFIRM_CHECKOUT"
            return bill + "<br><br>Please confirm if you would like to proceed with this order. (Yes/No)"

        # State Machine
        state = session["state"]
        
        # 1. CONFIRM CHECKOUT
        if state == "CONFIRM_CHECKOUT":
            if "yes" in msg or "confirm" in msg:
                total = 0 # Recalculate for final msg
                for item in session["order"]: total += self.calculate_item_price(item)
                tax = total * self.kb["tax_rate"]
                final_total = total + tax
                
                # Clear session
                del sessions[session_id]
                return f"Thank you. Your order has been placed. The final total is ${final_total:.2f}. We hope you enjoy your meal."
            elif "no" in msg:
                session["state"] = "IDLE"
                return "Understood. The order remains open. What would you like to add or change?"

        # 2. ITEM BUILDER FLOW
        # Check if user is trying to modify existing order
        if "remove" in msg:
            # Simple removal logic: remove by pizza name
            for i, item in enumerate(session["order"]):
                if item["pizza"] in msg:
                    removed = session["order"].pop(i)
                    return f"I have removed {removed['quantity']} {removed['size']} {removed['pizza']} from your order."
            return "I could not find that item to remove. Please specify the name of the pizza."
            
        if "change" in msg and "size" in msg:
            # "change pepperoni size to large"
            for item in session["order"]:
                if item["pizza"] in msg:
                    # Find new size
                    for size in ["small", "medium", "large"]:
                        if size in msg:
                            old_size = item["size"]
                            item["size"] = size
                            return f"I have updated the {item['pizza']} size from {old_size} to {size}."
            return "I could not identify which item to update or the new size."

        if "change" in msg and "quantity" in msg:
             # "change pepperoni quantity to 3"
            for item in session["order"]:
                if item["pizza"] in msg:
                    # Find number
                    nums = re.findall(r'\d+', msg)
                    if nums:
                        item["quantity"] = int(nums[0])
                        return f"I have updated the {item['pizza']} quantity to {item['quantity']}."
            return "I could not identify which item to update."

        # Active Item Building
        if session["current_item"]:
            item = session["current_item"]
            
            if state == "ASK_SIZE":
                # Expecting size
                found_size = None
                for size in self.kb["pizzas"][item["pizza"]]["sizes"]:
                    if size in msg:
                        found_size = size
                        break
                
                if found_size:
                    item["size"] = found_size
                    session["state"] = "ASK_QUANTITY"
                    return f"Certainly, {found_size}. How many {item['pizza']} pizzas would you like to order?"
                else:
                    sizes = ", ".join(self.kb["pizzas"][item["pizza"]]["sizes"].keys())
                    return f"Please select a valid size: {sizes}."

            elif state == "ASK_QUANTITY":
                # Expecting number
                nums = re.findall(r'\d+', msg)
                qty = 1
                if nums:
                    qty = int(nums[0])
                elif "one" in msg: qty = 1
                elif "two" in msg: qty = 2
                elif "three" in msg: qty = 3
                
                item["quantity"] = qty
                session["state"] = "ASK_TOPPINGS"
                return f"You have selected {qty} {item['size']} {item['pizza']}(s). Would you like to add any extra toppings? (e.g., Cheese, Mushrooms, or 'None')"

            elif state == "ASK_TOPPINGS":
                # Expecting toppings or 'no'
                if "no" in msg or "none" in msg or "nothing" in msg:
                    pass # No toppings
                else:
                    for topping in self.kb["toppings"]:
                        if topping in msg:
                            item["toppings"].append(topping)
                
                # Commit item
                session["order"].append(item)
                session["current_item"] = None
                session["state"] = "IDLE"
                
                # Confirm
                toppings_str = f" with {', '.join(item['toppings'])}" if item['toppings'] else ""
                return f"I have added {item['quantity']} {item['size']} {item['pizza']}{toppings_str} to your order. Would you like to order anything else?"

        # 3. START NEW ORDER (IDLE)
        # Check for pizza names
        found_pizza = None
        for pizza in self.kb["pizzas"]:
            if pizza in msg:
                found_pizza = pizza
                break
        
        if found_pizza:
            # Initialize new item
            session["current_item"] = {
                "pizza": found_pizza,
                "size": None,
                "quantity": 1,
                "toppings": []
            }
            
            # Check if size was already provided
            for size in self.kb["pizzas"][found_pizza]["sizes"]:
                if size in msg:
                    session["current_item"]["size"] = size
            
            if session["current_item"]["size"]:
                # Skip to quantity
                session["state"] = "ASK_QUANTITY"
                return f"Very well, {session['current_item']['size']} {found_pizza}. How many would you like?"
            else:
                session["state"] = "ASK_SIZE"
                sizes = ", ".join(self.kb["pizzas"][found_pizza]["sizes"].keys())
                return f"You have selected {found_pizza}. What size would you like? ({sizes})"

        # Default Fallback
        if state == "IDLE":
            if any(x in msg for x in ["hi", "hello", "hey"]):
                return f"Welcome to {self.kb['restaurant_name']}. I will be your waiter today. How may I assist you?"
            return "I apologize, but I did not understand that. You may ask for the menu or place an order."
            
        return "I apologize for the confusion. Let us start over. What would you like to order?"

chatbot = ChatBot()

@app.post("/chat", response_model=ChatResponse)
async def chat(request: ChatRequest):
    response = chatbot.process_message(request.message, request.session_id)
    return ChatResponse(response=response)

@app.get("/")
async def read_index():
    return FileResponse('index.html')

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)
