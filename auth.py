import requests
from config import API_KEY, API_SECRET, REDIRECT_URI


def get_access_token(auth_code):
    """
    Exchange authorization code for access token
    
    Args:
        auth_code: The authorization code from the redirect URL
    
    Returns:
        Access token string
    """
    url = "https://api.upstox.com/v2/login/authorization/token"
    
    headers = {
        "accept": "application/json",
        "Content-Type": "application/x-www-form-urlencoded"
    }
    
    data = {
        "code": auth_code,
        "client_id": API_KEY,
        "client_secret": API_SECRET,
        "redirect_uri": REDIRECT_URI,
        "grant_type": "authorization_code"
    }
    
    try:
        response = requests.post(url, data=data, headers=headers)
        response.raise_for_status()
        token_data = response.json()
        
        print("\n" + "="*60)
        print("✓ SUCCESS! Token generated")
        print("="*60)
        print(f"\nAccess Token:\n{token_data['access_token']}")
        print("\n" + "="*60)
        print("\nCopy this token and paste it in config.py")
        print("Replace the ACCESS_TOKEN value with this new token")
        print("="*60)
        
        return token_data['access_token']
        
    except requests.exceptions.RequestException as e:
        print(f"❌ Error: {e}")
        if hasattr(e.response, 'text'):
            print(f"Response: {e.response.text}")
        return None


if __name__ == "__main__":
    print("\n" + "="*60)
    print("UPSTOX ACCESS TOKEN GENERATOR")
    print("="*60)
    
    auth_code = input("\nPaste your authorization code here: ").strip()
    
    if auth_code:
        access_token = get_access_token(auth_code)
        
        if access_token:
            print("\n✓ Done! Update config.py with the new token")
        else:
            print("\n✗ Failed to generate token")
            print("\nMake sure:")
            print("  1. Authorization code is correct")
            print("  2. Code hasn't expired (use it immediately)")
            print("  3. API_KEY and API_SECRET in config.py are correct")
    else:
        print("\n✗ No authorization code provided")