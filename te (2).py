def validate_integer():
    try:
        value = int(input("Enter a whole number: "))
        print(f"✅ You entered: {value}")
        return value
    except ValueError:
        print("❌ That's not a valid whole number!")
        return None

result = validate_integer()
if result is not None:
    print(f"Double it: {result * 2}")