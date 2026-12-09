from graph import graph

config = {"configurable" : {"thread_id" : "session-1"}}

while True:
    user_input = input("You (q to exit | quit): ")
    if user_input.lower() in ("q", "exit", "quit"):
        break
    try:
        result = graph.invoke({"messages" : [("user", user_input)]}, config)
    except Exception as e:
        print(f"Bot: Sorry, the Gemini API failed ({e}). Please try again.")
        continue
    print("Bot: ", result["messages"][-1].text)
