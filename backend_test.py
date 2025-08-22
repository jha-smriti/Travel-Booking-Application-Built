import requests
import sys
import json
from datetime import datetime, timedelta

class TravelBookingAPITester:
    def __init__(self, base_url="https://delta-booking-etl.preview.emergentagent.com"):
        self.base_url = base_url
        self.api_url = f"{base_url}/api"
        self.token = None
        self.user_id = None
        self.tests_run = 0
        self.tests_passed = 0
        self.test_results = []

    def log_test(self, name, success, details=""):
        """Log test results"""
        self.tests_run += 1
        if success:
            self.tests_passed += 1
            print(f"✅ {name} - PASSED")
        else:
            print(f"❌ {name} - FAILED: {details}")
        
        self.test_results.append({
            "name": name,
            "success": success,
            "details": details
        })

    def run_test(self, name, method, endpoint, expected_status, data=None, headers=None):
        """Run a single API test"""
        url = f"{self.api_url}/{endpoint}"
        test_headers = {'Content-Type': 'application/json'}
        
        if self.token:
            test_headers['Authorization'] = f'Bearer {self.token}'
        
        if headers:
            test_headers.update(headers)

        try:
            if method == 'GET':
                response = requests.get(url, headers=test_headers, timeout=10)
            elif method == 'POST':
                response = requests.post(url, json=data, headers=test_headers, timeout=10)
            elif method == 'PUT':
                response = requests.put(url, json=data, headers=test_headers, timeout=10)
            elif method == 'DELETE':
                response = requests.delete(url, headers=test_headers, timeout=10)

            success = response.status_code == expected_status
            
            if success:
                self.log_test(name, True)
                try:
                    return True, response.json()
                except:
                    return True, response.text
            else:
                error_msg = f"Expected {expected_status}, got {response.status_code}"
                try:
                    error_detail = response.json()
                    error_msg += f" - {error_detail}"
                except:
                    error_msg += f" - {response.text[:200]}"
                
                self.log_test(name, False, error_msg)
                return False, {}

        except Exception as e:
            self.log_test(name, False, f"Request failed: {str(e)}")
            return False, {}

    def test_data_initialization(self):
        """Test sample data initialization"""
        print("\n🔧 Testing Data Initialization...")
        success, response = self.run_test(
            "Initialize Sample Data",
            "POST",
            "init-data",
            200
        )
        return success

    def test_user_registration(self):
        """Test user registration"""
        print("\n👤 Testing User Registration...")
        
        # Generate unique test user
        timestamp = datetime.now().strftime('%H%M%S')
        test_user_data = {
            "email": f"test_user_{timestamp}@example.com",
            "password": "TestPass123!",
            "full_name": f"Test User {timestamp}",
            "phone": "+1234567890"
        }
        
        success, response = self.run_test(
            "User Registration",
            "POST",
            "auth/register",
            200,
            data=test_user_data
        )
        
        if success and 'access_token' in response:
            self.token = response['access_token']
            self.user_id = response['user']['id']
            print(f"   📝 Registered user: {test_user_data['email']}")
            print(f"   🔑 Token obtained: {self.token[:20]}...")
            return True
        
        return False

    def test_user_login(self):
        """Test user login with existing user"""
        print("\n🔐 Testing User Login...")
        
        # First register a user for login test
        timestamp = datetime.now().strftime('%H%M%S')
        login_user_data = {
            "email": f"login_test_{timestamp}@example.com",
            "password": "LoginTest123!",
            "full_name": f"Login Test User {timestamp}"
        }
        
        # Register user first
        reg_success, reg_response = self.run_test(
            "Register User for Login Test",
            "POST",
            "auth/register",
            200,
            data=login_user_data
        )
        
        if not reg_success:
            return False
        
        # Now test login
        login_data = {
            "email": login_user_data["email"],
            "password": login_user_data["password"]
        }
        
        success, response = self.run_test(
            "User Login",
            "POST",
            "auth/login",
            200,
            data=login_data
        )
        
        if success and 'access_token' in response:
            print(f"   📝 Login successful for: {login_data['email']}")
            return True
        
        return False

    def test_get_current_user(self):
        """Test getting current user info"""
        print("\n👤 Testing Get Current User...")
        
        if not self.token:
            self.log_test("Get Current User", False, "No authentication token available")
            return False
        
        success, response = self.run_test(
            "Get Current User Info",
            "GET",
            "auth/me",
            200
        )
        
        if success and 'email' in response:
            print(f"   📧 User email: {response['email']}")
            print(f"   👤 User name: {response['full_name']}")
            return True
        
        return False

    def test_hotel_listing(self):
        """Test hotel listing"""
        print("\n🏨 Testing Hotel Listing...")
        
        success, response = self.run_test(
            "Get Hotels List",
            "GET",
            "hotels",
            200
        )
        
        if success and isinstance(response, list):
            print(f"   📊 Found {len(response)} hotels")
            
            # Check if we have the expected sample hotels
            expected_hotels = [
                "Paradise Resort & Spa",
                "Modern Luxury Hotel", 
                "Mountain View Resort",
                "Executive Business Hotel"
            ]
            
            found_hotels = [hotel['name'] for hotel in response]
            print(f"   🏨 Hotel names: {found_hotels}")
            
            for expected in expected_hotels:
                if expected in found_hotels:
                    print(f"   ✅ Found expected hotel: {expected}")
                else:
                    print(f"   ⚠️  Missing expected hotel: {expected}")
            
            return True
        
        return False

    def test_hotel_search(self):
        """Test hotel search functionality"""
        print("\n🔍 Testing Hotel Search...")
        
        # Test search for Bali
        search_data = {
            "destination": "Bali",
            "check_in_date": (datetime.now() + timedelta(days=7)).strftime('%Y-%m-%d'),
            "check_out_date": (datetime.now() + timedelta(days=10)).strftime('%Y-%m-%d'),
            "guests": 2
        }
        
        success, response = self.run_test(
            "Search Hotels - Bali",
            "POST",
            "search",
            200,
            data=search_data
        )
        
        if success and 'results' in response:
            results = response['results']
            print(f"   📊 Search results: {len(results)} hotels found")
            print(f"   🎯 Total results: {response.get('total_results', 0)}")
            
            # Check if Paradise Resort & Spa is found (it's in Bali)
            bali_hotel_found = False
            for result in results:
                hotel = result['hotel']
                if 'Paradise Resort' in hotel['name'] and hotel['city'].lower() == 'bali':
                    bali_hotel_found = True
                    print(f"   ✅ Found Bali hotel: {hotel['name']}")
                    print(f"   🏨 Available rooms: {len(result['available_rooms'])}")
                    break
            
            if not bali_hotel_found:
                print("   ⚠️  Paradise Resort & Spa not found in Bali search")
            
            return True
        
        return False

    def test_hotel_search_singapore(self):
        """Test hotel search for Singapore"""
        print("\n🔍 Testing Hotel Search - Singapore...")
        
        search_data = {
            "destination": "Singapore",
            "check_in_date": (datetime.now() + timedelta(days=14)).strftime('%Y-%m-%d'),
            "check_out_date": (datetime.now() + timedelta(days=17)).strftime('%Y-%m-%d'),
            "guests": 1
        }
        
        success, response = self.run_test(
            "Search Hotels - Singapore",
            "POST",
            "search",
            200,
            data=search_data
        )
        
        if success and 'results' in response:
            results = response['results']
            print(f"   📊 Singapore search results: {len(results)} hotels found")
            
            # Check if Modern Luxury Hotel is found
            singapore_hotel_found = False
            for result in results:
                hotel = result['hotel']
                if 'Modern Luxury' in hotel['name'] and hotel['city'].lower() == 'singapore':
                    singapore_hotel_found = True
                    print(f"   ✅ Found Singapore hotel: {hotel['name']}")
                    break
            
            if not singapore_hotel_found:
                print("   ⚠️  Modern Luxury Hotel not found in Singapore search")
            
            return True
        
        return False

    def test_invalid_endpoints(self):
        """Test error handling for invalid endpoints"""
        print("\n❌ Testing Error Handling...")
        
        # Test non-existent hotel
        success, response = self.run_test(
            "Get Non-existent Hotel",
            "GET",
            "hotels/non-existent-id",
            404
        )
        
        # Test invalid login
        invalid_login = {
            "email": "nonexistent@example.com",
            "password": "wrongpassword"
        }
        
        success2, response2 = self.run_test(
            "Invalid Login Credentials",
            "POST",
            "auth/login",
            400,
            data=invalid_login
        )
        
        return success and success2

    def test_hotel_filters(self):
        """Test hotel filtering"""
        print("\n🔧 Testing Hotel Filters...")
        
        # Test filter by city
        success1, response1 = self.run_test(
            "Filter Hotels by City",
            "GET",
            "hotels?city=Singapore",
            200
        )
        
        if success1 and isinstance(response1, list):
            singapore_hotels = [h for h in response1 if h['city'].lower() == 'singapore']
            print(f"   🏙️  Singapore hotels found: {len(singapore_hotels)}")
        
        # Test filter by category
        success2, response2 = self.run_test(
            "Filter Hotels by Category",
            "GET",
            "hotels?category=luxury",
            200
        )
        
        if success2 and isinstance(response2, list):
            luxury_hotels = [h for h in response2 if h['category'] == 'luxury']
            print(f"   ⭐ Luxury hotels found: {len(luxury_hotels)}")
        
        return success1 and success2

    def run_all_tests(self):
        """Run all API tests"""
        print("🚀 Starting Travel Booking API Tests...")
        print(f"🌐 Testing API at: {self.api_url}")
        print("=" * 60)
        
        # Test sequence
        tests = [
            self.test_data_initialization,
            self.test_user_registration,
            self.test_get_current_user,
            self.test_user_login,
            self.test_hotel_listing,
            self.test_hotel_search,
            self.test_hotel_search_singapore,
            self.test_hotel_filters,
            self.test_invalid_endpoints,
        ]
        
        for test in tests:
            try:
                test()
            except Exception as e:
                print(f"❌ Test {test.__name__} failed with exception: {str(e)}")
        
        # Print summary
        print("\n" + "=" * 60)
        print("📊 TEST SUMMARY")
        print("=" * 60)
        print(f"Total tests run: {self.tests_run}")
        print(f"Tests passed: {self.tests_passed}")
        print(f"Tests failed: {self.tests_run - self.tests_passed}")
        print(f"Success rate: {(self.tests_passed/self.tests_run*100):.1f}%" if self.tests_run > 0 else "0%")
        
        # Print failed tests
        failed_tests = [t for t in self.test_results if not t['success']]
        if failed_tests:
            print("\n❌ FAILED TESTS:")
            for test in failed_tests:
                print(f"   • {test['name']}: {test['details']}")
        
        print("\n" + "=" * 60)
        
        return self.tests_passed == self.tests_run

def main():
    """Main test runner"""
    tester = TravelBookingAPITester()
    
    try:
        success = tester.run_all_tests()
        return 0 if success else 1
    except Exception as e:
        print(f"❌ Test suite failed with error: {str(e)}")
        return 1

if __name__ == "__main__":
    sys.exit(main())