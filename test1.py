print("Hello, World!")
# Create a new text file and write text into it

file_name = "example.txt"

with open(file_name, "w") as file:
    file.write("This is created by Python. Hello from Vaidik!")

print(f"File '{file_name}' has been created successfully.")