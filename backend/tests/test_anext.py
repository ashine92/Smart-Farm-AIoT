import asyncio

async def my_generator():
    print("Generator starting sleep...")
    try:
        await asyncio.sleep(5)
        yield "Hello"
    except asyncio.CancelledError:
        print("Generator was cancelled!")
        raise

async def main():
    iterator = my_generator().__aiter__()
    try:
        print("Waiting for next with timeout...")
        await asyncio.wait_for(iterator.__anext__(), timeout=2)
    except asyncio.TimeoutError:
        print("Timeout! Trying next again...")
        try:
            await iterator.__anext__()
            print("Next succeeded!")
        except Exception as e:
            print(f"Exception on second next: {e}")

asyncio.run(main())