import httpx
import asyncio

async def test():
    async with httpx.AsyncClient() as client:
        # Register
        reg_res = await client.post("http://localhost:8000/api/v1/auth/register", json={
            "username": "tester",
            "email": "tester@test.com",
            "password": "password123",
            "full_name": "Tester"
        })
        print("Register:", reg_res.status_code, reg_res.text)
        
        # Login
        log_res = await client.post("http://localhost:8000/api/v1/auth/login", json={
            "username": "tester@test.com",
            "password": "password123"
        })
        print("Login:", log_res.status_code, log_res.text)

asyncio.run(test())
