
import requests
import random
import threading
import time
import string
import uuid
import hashlib
import json
import urllib.parse
import functools
from typing import List, Dict, Optional
from colorama import Fore, Style, init
from concurrent.futures import ThreadPoolExecutor, as_completed
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

# Khởi tạo colorama
init(autoreset=True)

class ProxyManager:
    def __init__(self, proxy_file: str = "proxy.txt"):
        """
        Khởi tạo ProxyManager với file proxy
        
        Args:
            proxy_file (str): Đường dẫn file chứa danh sách proxy
        """
        self.proxy_file = proxy_file
        self.proxies = []
        self.current_proxy_index = 0
        self.lock = threading.Lock()
        
        # Danh sách proxy mặc định - sẽ load từ file hoặc dùng default
        self.default_proxies = [
            # SOCKS5 proxies with auth
            ("142.111.48.253", 7030, "trong288", "trong2808", "socks5"),
            ("198.23.239.134", 6540, "trong288", "trong2808", "socks5"),
            ("45.38.107.97", 6014, "trong288", "trong2808", "socks5"),
            ("107.172.163.27", 6543, "trong288", "trong2808", "socks5"),
            ("64.137.96.74", 6641, "trong288", "trong2808", "socks5"),
            ("154.203.43.247", 5536, "trong288", "trong2808", "socks5"),
            ("84.247.60.125", 6095, "trong288", "trong2808", "socks5"),
            ("216.10.27.159", 6837, "trong288", "trong2808", "socks5"),
            ("142.111.67.146", 5611, "trong288", "trong2808", "socks5"),
            ("142.111.48.253", 7030, "dkjcpdwl", "rhx9ae0ogpck", "socks5"),
            ("142.147.128.93", 6593, "dkjcpdwl", "rhx9ae0ogpck", "socks5"),
            # Tor SOCKS5 proxies (no auth needed)
            ("127.0.0.1", 1080, None, None, "tor"),
            ("127.0.0.1", 9050, None, None, "tor"), 
            ("127.0.0.1", 9052, None, None, "tor"),
            ("127.0.0.1", 10050, None, None, "tor"),
            ("127.0.0.1", 10051, None, None, "tor"),
            ("127.0.0.1", 10052, None, None, "tor"),
            ("127.0.0.1", 10053, None, None, "tor"),
        ]
        
        self.load_proxies()

    def detect_proxy_type(self, host: str, port: int) -> str:
        """
        Phát hiện loại proxy dựa trên host và port
        
        Args:
            host (str): Địa chỉ host
            port (int): Số port
            
        Returns:
            str: Loại proxy (tor, socks5, http)
        """
        # Các port thường dùng cho Tor
        tor_ports = [1080, 9050, 9051, 9052, 10050, 10051, 10052, 10053]
        
        if host in ["127.0.0.1", "localhost"] and port in tor_ports:
            return "tor"
        elif port in [1080, 1081, 9050, 9051]:  # Thường là SOCKS ports
            return "socks5"
        else:
            return "http"

    def format_proxy(self, proxy_data) -> Optional[Dict[str, str]]:
        """
        Chuyển đổi proxy thành format dict cho requests với hỗ trợ SOCKS5/Tor đúng cách
        
        Args:
            proxy_data: Có thể là string hoặc tuple (host, port, user, pass, type)
            
        Returns:
            Dict[str, str]: Dictionary với format cho requests
        """
        try:
            if isinstance(proxy_data, str):
                # Xử lý string format
                proxy_string = proxy_data.strip()
                
                # Nếu đã có protocol, giữ nguyên
                if proxy_string.startswith(('http://', 'https://', 'socks4://', 'socks5://', 'socks5h://')):
                    return {
                        'http': proxy_string,
                        'https': proxy_string
                    }
                
                # Parse ip:port hoặc user:pass@ip:port
                if '@' in proxy_string:
                    auth_part, ip_port = proxy_string.split('@', 1)
                    ip, port = ip_port.split(':')
                    user, password = auth_part.split(':')
                    proxy_type = self.detect_proxy_type(ip, int(port))
                else:
                    ip, port = proxy_string.split(':')
                    user = password = None
                    proxy_type = self.detect_proxy_type(ip, int(port))
                
                return self._build_proxy_url(ip, int(port), user, password, proxy_type)
                
            elif isinstance(proxy_data, tuple) and len(proxy_data) >= 4:
                # Xử lý tuple format (host, port, user, pass, [type])
                host, port, user, password = proxy_data[:4]
                proxy_type = proxy_data[4] if len(proxy_data) > 4 else self.detect_proxy_type(host, port)
                
                return self._build_proxy_url(host, port, user, password, proxy_type)
            
            return None
            
        except Exception as e:
            print(f"Lỗi format proxy {proxy_data}: {e}")
            return None

    def _build_proxy_url(self, host: str, port: int, user: str, password: str, proxy_type: str) -> Dict[str, str]:
        """
        Xây dựng URL proxy đúng format cho từng loại
        
        Args:
            host (str): Host
            port (int): Port  
            user (str): Username (có thể None)
            password (str): Password (có thể None)
            proxy_type (str): Loại proxy
            
        Returns:
            Dict[str, str]: Dictionary proxy URL
        """
        if proxy_type in ["tor", "socks5"]:
            # Sử dụng socks5h:// để DNS resolve qua proxy (quan trọng cho Tor)
            if user and password:
                proxy_url = f"socks5h://{user}:{password}@{host}:{port}"
            else:
                proxy_url = f"socks5h://{host}:{port}"
        elif proxy_type == "socks4":
            if user and password:
                proxy_url = f"socks4://{user}:{password}@{host}:{port}"
            else:
                proxy_url = f"socks4://{host}:{port}"
        else:  # HTTP/HTTPS
            if user and password:
                proxy_url = f"http://{user}:{password}@{host}:{port}"
            else:
                proxy_url = f"http://{host}:{port}"
        
        return {
            'http': proxy_url,
            'https': proxy_url
        }

    def load_proxies(self):
        """
        Tải danh sách proxy từ file hoặc sử dụng default
        """
        self.proxies = []
        
        # Thử load từ file trước
        try:
            with open(self.proxy_file, 'r', encoding='utf-8') as f:
                lines = f.readlines()
                
            for line in lines:
                line = line.strip()
                if line and not line.startswith('#'):
                    proxy_dict = self.format_proxy(line)
                    if proxy_dict:
                        self.proxies.append(proxy_dict)
                        
            if self.proxies:
                print(f"🔗 Đã tải {len(self.proxies)} proxy từ file {self.proxy_file}")
            else:
                raise FileNotFoundError("File proxy trống")
                
        except FileNotFoundError:
            # Nếu không có file, dùng default proxies
            for proxy_tuple in self.default_proxies:
                proxy_dict = self.format_proxy(proxy_tuple)
                if proxy_dict:
                    self.proxies.append(proxy_dict)
            
            print(f"🔗 Đã tải {len(self.proxies)} proxy mặc định")
        
        if self.proxies:
            print("✅ Proxy đã sẵn sàng sử dụng!")
        else:
            print("❌ Không có proxy nào khả dụng!")
    
    def get_random_proxy(self) -> Optional[Dict[str, str]]:
        """
        Lấy một proxy ngẫu nhiên từ danh sách
        
        Returns:
            Dict[str, str]: Dictionary proxy hoặc None nếu không có proxy
        """
        if not self.proxies:
            return None
        
        with self.lock:
            return random.choice(self.proxies)
    
    def get_next_proxy(self) -> Optional[Dict[str, str]]:
        """
        Lấy proxy tiếp theo theo thứ tự (round-robin)
        
        Returns:
            Dict[str, str]: Dictionary proxy hoặc None nếu không có proxy
        """
        if not self.proxies:
            return None
        
        with self.lock:
            proxy = self.proxies[self.current_proxy_index]
            self.current_proxy_index = (self.current_proxy_index + 1) % len(self.proxies)
            return proxy
    
    def test_proxy(self, proxy: Dict[str, str], timeout: int = 10) -> bool:
        """
        Test xem proxy có hoạt động không - hỗ trợ HTTP, SOCKS5 và Tor
        
        Args:
            proxy (Dict[str, str]): Dictionary proxy
            timeout (int): Thời gian timeout
            
        Returns:
            bool: True nếu proxy hoạt động, False nếu không
        """
        try:
            proxy_url = proxy.get('http', '')
            
            # Đối với SOCKS5/Tor, test với HTTPS để đảm bảo hoạt động đúng
            if proxy_url.startswith(('socks5', 'socks4')):
                # Test với HTTPS endpoint để đảm bảo SOCKS proxy hoạt động
                test_urls = [
                    'https://httpbin.org/ip',
                    'https://api.ipify.org?format=json',
                    'http://httpbin.org/ip'  # Fallback HTTP
                ]
            else:
                # HTTP proxy test với cả HTTP và HTTPS
                test_urls = [
                    'http://httpbin.org/ip',
                    'https://httpbin.org/ip'
                ]
            
            for test_url in test_urls:
                try:
                    response = requests.get(
                        test_url,
                        proxies=proxy,
                        timeout=timeout,
                        verify=False  # Tắt SSL verify cho test nhanh
                    )
                    if response.status_code == 200:
                        return True
                except:
                    continue
                    
            return False
        except Exception as e:
            return False
    
    def get_working_proxy(self, timeout: int = 10) -> Optional[Dict[str, str]]:
        """
        Lấy một proxy đang hoạt động
        
        Args:
            timeout (int): Thời gian timeout cho test
            
        Returns:
            Dict[str, str]: Dictionary proxy hoạt động hoặc None
        """
        if not self.proxies:
            return None
        
        # Thử tối đa 5 proxy
        for _ in range(min(5, len(self.proxies))):
            proxy = self.get_random_proxy()
            if proxy and self.test_proxy(proxy, timeout):
                return proxy
        
        return None

# Khởi tạo ProxyManager global
proxy_manager = ProxyManager()

def make_request_with_proxy(method: str, url: str, use_proxy: bool = True, max_retries: int = 3, auto_headers: bool = True, **kwargs) -> requests.Response:
    """
    Thực hiện HTTP request với proxy tự động và retry logic, auto-detect headers/cookies
    
    Args:
        method (str): HTTP method (GET, POST, PUT, DELETE, etc.)
        url (str): URL để request
        use_proxy (bool): Có sử dụng proxy không
        max_retries (int): Số lần thử lại tối đa
        auto_headers (bool): Tự động generate headers/cookies theo domain
        **kwargs: Các tham số khác cho requests
        
    Returns:
        requests.Response: Response object
    """
    # Thêm timeout mặc định nếu không có
    if 'timeout' not in kwargs:
        kwargs['timeout'] = 30
    
    # Auto-generate headers và cookies nếu không có
    if auto_headers:
        if 'headers' not in kwargs:
            kwargs['headers'] = header_generator.generate_domain_specific_headers(url)
        else:
            # Merge với headers có sẵn
            auto_headers_dict = header_generator.generate_domain_specific_headers(url)
            auto_headers_dict.update(kwargs['headers'])
            kwargs['headers'] = auto_headers_dict
        
        if 'cookies' not in kwargs:
            kwargs['cookies'] = header_generator.generate_domain_specific_cookies(url)
    
    last_error = None
    
    if use_proxy and proxy_manager.proxies:
        # Thử với proxy, có retry logic
        for attempt in range(max_retries):
            proxy = proxy_manager.get_next_proxy()
            if proxy:
                try:
                    print(f"🔗 Thử proxy {proxy['http'].split('@')[-1].split('://')[-1]} (lần {attempt + 1})")
                    kwargs['proxies'] = proxy
                    response = requests.request(method, url, **kwargs)
                    print(f"✅ Thành công với proxy")
                    return response
                except (requests.exceptions.ProxyError, 
                       requests.exceptions.ConnectTimeout,
                       requests.exceptions.ConnectionError) as e:
                    print(f"❌ Proxy thất bại: {str(e)[:100]}...")
                    last_error = e
                    continue
                except Exception as e:
                    print(f"⚠️  Lỗi khác: {str(e)[:100]}...")
                    last_error = e
                    continue
        
        # Nếu tất cả proxy đều thất bại, thử không dùng proxy
        print("🔄 Tất cả proxy thất bại, thử không dùng proxy...")
    
    # Thực hiện request không dùng proxy
    try:
        if 'proxies' in kwargs:
            del kwargs['proxies']
        print(f"🌐 Thực hiện request trực tiếp: {method} {url[:50]}...")
        response = requests.request(method, url, **kwargs)
        print(f"✅ Thành công không dùng proxy")
        return response
    except Exception as e:
        print(f"❌ Request thất bại hoàn toàn: {str(e)[:100]}...")
        raise e

def post_with_proxy(url: str, **kwargs) -> requests.Response:
    """
    Thực hiện POST request với proxy
    
    Args:
        url (str): URL để POST
        **kwargs: Các tham số khác
        
    Returns:
        requests.Response: Response object
    """
    return make_request_with_proxy('POST', url, **kwargs)

def get_with_proxy(url: str, **kwargs) -> requests.Response:
    """
    Thực hiện GET request với proxy
    
    Args:
        url (str): URL để GET
        **kwargs: Các tham số khác
        
    Returns:
        requests.Response: Response object
    """
    return make_request_with_proxy('GET', url, **kwargs)

def options_with_proxy(url: str, **kwargs) -> requests.Response:
    """
    Thực hiện OPTIONS request với proxy
    
    Args:
        url (str): URL để OPTIONS
        **kwargs: Các tham số khác
        
    Returns:
        requests.Response: Response object
    """
    return make_request_with_proxy('OPTIONS', url, **kwargs)

def put_with_proxy(url: str, **kwargs) -> requests.Response:
    """
    Thực hiện PUT request với proxy
    
    Args:
        url (str): URL để PUT
        **kwargs: Các tham số khác
        
    Returns:
        requests.Response: Response object
    """
    return make_request_with_proxy('PUT', url, **kwargs)

def delete_with_proxy(url: str, **kwargs) -> requests.Response:
    """
    Thực hiện DELETE request với proxy
    
    Args:
        url (str): URL để DELETE
        **kwargs: Các tham số khác
        
    Returns:
        requests.Response: Response object
    """
    return make_request_with_proxy('DELETE', url, **kwargs)

def reload_proxies():
    """
    Tải lại danh sách proxy từ file
    """
    proxy_manager.load_proxies()

def get_proxy_count() -> int:
    return len(proxy_manager.proxies)

def set_proxy_file(file_path: str):
    proxy_manager.proxy_file = file_path
    proxy_manager.load_proxies()


class SuperRandomHeaders:
    """Generator cho headers và cookies siêu random và realistic với auto-detection - Tấm chắn bảo vệ ẩn danh"""
    
    def __init__(self):
        # Map các domain với headers/cookies đặc biệt - MỞ RỘNG THÊM NHIỀU DOMAIN
        self.domain_configs = {
            'vietloan.vn': {
                'required_headers': ['authority', 'origin', 'referer', 'x-csrf-token', 'x-xsrf-token'],
                'required_cookies': ['XSRF-TOKEN', 'sessionid', 'utm_uid', 'laravel_session', '_token'],
                'content_type': 'application/x-www-form-urlencoded; charset=UTF-8'
            },
            'takomo.vn': {
                'required_headers': ['authority', 'accept', 'content-type', 'authorization'],
                'required_cookies': ['_cabinet_key', '__sbref'],
                'content_type': 'application/json;charset=UTF-8'
            },
            'viettelpay.vn': {
                'required_headers': ['product', 'authority-party', 'channel', 'type-os', 'app-version', 'imei', 'x-request-id'],
                'required_cookies': ['device_id', 'session_token'],
                'content_type': 'application/json; charset=UTF-8'
            },
            'fptplay.net': {
                'required_headers': ['x-did', 'client-id', 'device-id'],
                'required_cookies': ['fpt_uuid', 'device_token'],
                'content_type': 'application/json; charset=UTF-8'
            },
            'api.ahamove.com': {
                'required_headers': ['content-type', 'x-ahamove-platform', 'x-ahamove-version'],
                'required_cookies': ['ahamove_session', 'device_uuid'],
                'content_type': 'application/json;charset=UTF-8'
            },
            'fptshop.com.vn': {
                'required_headers': ['x-requested-with', 'content-type'],
                'required_cookies': ['fpt_uuid', 'log_session', 'ajs_group_id'],
                'content_type': 'application/x-www-form-urlencoded; charset=UTF-8'
            },
            'concung.com': {
                'required_headers': ['x-requested-with', 'content-type'],
                'required_cookies': ['PHPSESSID', 'statictoken', 'captcha_key'],
                'content_type': 'application/x-www-form-urlencoded; charset=UTF-8'
            },
            'vayvnd.vn': {
                'required_headers': ['site-id', 'content-type'],
                'required_cookies': ['_gcl_aw', '_gcl_au', 'trackingId'],
                'content_type': 'application/json; charset=utf-8'
            },
            'dienmayxanh.com': {
                'required_headers': ['x-requested-with', '__RequestVerificationToken'],
                'required_cookies': ['DMX_Personal', 'DMX_View', '__RequestVerificationToken'],
                'content_type': 'application/x-www-form-urlencoded; charset=UTF-8'
            },
            'vietteltelecom.vn': {
                'required_headers': ['X-CSRF-TOKEN', 'content-type'],
                'required_cookies': ['laravel_session', 'XSRF-TOKEN'],
                'content_type': 'application/json;charset=UTF-8'
            }
        }
        
        # THÊM DEFENSIVE HEADERS - Tấm chắn bảo vệ mạnh mẽ
        self.defensive_headers = [
            'x-forwarded-for',
            'x-real-ip', 
            'x-forwarded-proto',
            'x-forwarded-host',
            'x-client-ip',
            'x-remote-ip',
            'x-originating-ip',
            'x-cluster-client-ip',
            'cf-connecting-ip',
            'true-client-ip',
            'x-device-id',
            'x-session-id',
            'x-request-signature',
            'x-api-version',
            'x-client-version',
            'x-app-version',
            'x-platform',
            'x-os-version',
            'x-device-model',
            'x-screen-resolution'
        ]
        
        # THÊM STEALTH COOKIES - Cookies ẩn danh
        self.stealth_cookies = [
            '__cf_bm',
            '__cfruid', 
            'cf_clearance',
            '_cfuvid',
            '__ddg1',
            '__ddg2',
            '_pk_id',
            '_pk_ses',
            '_pk_ref',
            '_hjSessionUser',
            '_hjSession',
            '_hjIncludedInSessionSample',
            '_hjFirstSeen',
            '_hjAbsoluteSessionInProgress',
            'mousestats_vi',
            'mousestats_si',
            'ab.storage.deviceId',
            'con.ses.id',
            'con.unl.usr.id',
            'con.unl.cli.id',
            'desapp',
            'SERVERID'
        ]
        
        self.user_agents = [
            # Chrome Windows
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119.0.0.0 Safari/537.36',
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/118.0.0.0 Safari/537.36',
            'Mozilla/5.0 (Windows NT 11.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Mozilla/5.0 (Windows NT 11.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119.0.0.0 Safari/537.36',
            'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119.0.0.0 Safari/537.36',
            'Mozilla/5.0 (Macintosh; Intel Mac OS X 13_6_1) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Mozilla/5.0 (Macintosh; Intel Mac OS X 14_1) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119.0.0.0 Safari/537.36',
            'Mozilla/5.0 (X11; Ubuntu; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:120.0) Gecko/20100101 Firefox/120.0',
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:119.0) Gecko/20100101 Firefox/119.0',
            'Mozilla/5.0 (Windows NT 11.0; Win64; x64; rv:120.0) Gecko/20100101 Firefox/120.0',
    
            # Firefox macOS
            'Mozilla/5.0 (Macintosh; Intel Mac OS X 10.15; rv:120.0) Gecko/20100101 Firefox/120.0',
            'Mozilla/5.0 (Macintosh; Intel Mac OS X 14.1; rv:120.0) Gecko/20100101 Firefox/120.0',
    
            # Safari macOS
            'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.1 Safari/605.1.15',
            'Mozilla/5.0 (Macintosh; Intel Mac OS X 14_1) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.1 Safari/605.1.15',
    
            # Edge Windows
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36 Edg/120.0.0.0',
            'Mozilla/5.0 (Windows NT 11.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36 Edg/120.0.0.0',
    
            # Opera
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36 OPR/106.0.0.0',
            'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36 OPR/106.0.0.0',
    
            # Mobile Chrome Android
            'Mozilla/5.0 (Linux; Android 14; SM-G998B) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36',
            'Mozilla/5.0 (Linux; Android 13; SM-A536B) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36',
            'Mozilla/5.0 (Linux; Android 12; Pixel 6) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36',
            'Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36',
    
            # Mobile Safari iOS
            'Mozilla/5.0 (iPhone; CPU iPhone OS 17_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.1 Mobile/15E148 Safari/604.1',
            'Mozilla/5.0 (iPhone; CPU iPhone OS 16_7 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.6 Mobile/15E148 Safari/604.1',
            'Mozilla/5.0 (iPad; CPU OS 17_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.1 Mobile/15E148 Safari/604.1',
    
            # Samsung Internet
            'Mozilla/5.0 (Linux; Android 14; SM-G998B) AppleWebKit/537.36 (KHTML, like Gecko) SamsungBrowser/23.0 Chrome/115.0.0.0 Mobile Safari/537.36',
            'Mozilla/5.0 (Linux; Android 13; SM-A536B) AppleWebKit/537.36 (KHTML, like Gecko) SamsungBrowser/22.0 Chrome/111.0.0.0 Mobile Safari/537.36',
        
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36',
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36',
            'Mozilla/5.0 (Windows NT 11.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Mozilla/5.0 (Windows NT 11.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36',
            
            # Chrome macOS
            'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36',
            'Mozilla/5.0 (Macintosh; Intel Mac OS X 13_6_1) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            
            # Firefox
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:121.0) Gecko/20100101 Firefox/121.0',
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:122.0) Gecko/20100101 Firefox/122.0',
            'Mozilla/5.0 (Macintosh; Intel Mac OS X 10.15; rv:121.0) Gecko/20100101 Firefox/121.0',
            
            # Edge
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36 Edg/120.0.0.0',
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36 Edg/121.0.0.0',
            
            # Safari
            'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.2 Safari/605.1.15',
            'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.1 Safari/605.1.15',
        ]
        
        # Accept languages (realistic distribution)
        self.accept_languages = [
            'vi,vi-VN;q=0.9,en-US;q=0.8,en;q=0.7',
            'vi-VN,vi;q=0.9,en-US;q=0.8,en;q=0.7,fr;q=0.6',
            'vi,vi-VN;q=0.9,fr-FR;q=0.8,fr;q=0.7,en-US;q=0.6,en;q=0.5',
            'vi-VN,vi;q=0.9,en;q=0.8,fr;q=0.7,zh-CN;q=0.6',
            'en-US,en;q=0.9,vi;q=0.8,vi-VN;q=0.7',
            'en-US,en;q=0.9,vi-VN;q=0.8,vi;q=0.7,zh;q=0.6',
        ]
        
        # Platforms
        self.platforms = [
            ('Windows', 'Win32', '"Windows"'),
            ('Windows', 'Win32', '"Windows"'),  # Windows nhiều hơn
            ('macOS', 'MacIntel', '"macOS"'),
            ('Linux', 'Linux x86_64', '"Linux"'),
        ]
        
        # Screen resolutions
        self.screen_resolutions = [
            (1920, 1080), (1366, 768), (1536, 864), (1440, 900),
            (1920, 1200), (2560, 1440), (1680, 1050), (1280, 720)
        ]
    
    def generate_realistic_cookies(self):
        """Generate realistic cookies - TĂNG CƯỜNG BẢO VỆ ẨN DANH"""
        now_timestamp = int(time.time())
        random_id = str(uuid.uuid4())
        session_id = hashlib.md5(f"{random_id}{now_timestamp}".encode()).hexdigest()
        
        # Generate realistic tracking IDs
        fbp = f"fb.1.{now_timestamp - random.randint(86400, 604800)}.{random.randint(100000000000000000, 999999999999999999)}"
        ga_id = f"GA1.2.{random.randint(1000000000, 9999999999)}.{now_timestamp - random.randint(86400, 2592000)}"
        gid = f"GA1.2.{random.randint(100000000, 999999999)}.{now_timestamp - random.randint(0, 86400)}"
        
        # COOKIES CƠ BẢN - Luôn có
        cookies = {
            '_fbp': fbp,
            '_gcl_au': f'1.1.{random.randint(100000000, 999999999)}.{now_timestamp - random.randint(1, 86400)}',
            '_gcl_aw': f'GCL.{now_timestamp - random.randint(1, 86400)}.{self._generate_gcl_id()}',
            'mousestats_vi': ''.join(random.choices('abcdef0123456789', k=20)),
            'mousestats_si': ''.join(random.choices('abcdef0123456789', k=20)),
            '_tt_enable_cookie': '1',
            '_ttp': ''.join(random.choices('ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_', k=27)),
            '_ym_uid': f'{now_timestamp}{random.randint(100000000, 999999999)}',
            '_ym_d': str(now_timestamp - random.randint(0, 86400)),
            '_gid': gid,
            '_clck': f'{random.randint(10000, 99999)}%7C2%7C{random.choice(["fnc", "fnd", "fne", "fni", "fnh"])}%7C0%7C{random.randint(1000, 9999)}',
            '_ym_isad': str(random.randint(1, 2)),
            '__cfruid': hashlib.sha1(f'{session_id}{now_timestamp}'.encode()).hexdigest()[:32] + f'-{now_timestamp}',
            '_ym_visorc': random.choice(['w', 'b']),
            '_ga': ga_id,
        }
        
        # COOKIES BẢO VỆ CLOUDFLARE - Quan trọng cho bypass
        cloudflare_cookies = {
            '__cf_bm': self._generate_cf_bm(),
            'cf_clearance': self._generate_cf_clearance(),
            '_cfuvid': self._generate_cfuvid(),
        }
        cookies.update(cloudflare_cookies)
        
        # COOKIES SESSION VÀ TRACKING - Tăng tính thật
        session_cookies = {
            'PHPSESSID': hashlib.md5(f'{random_id}{now_timestamp}'.encode()).hexdigest(),
            'JSESSIONID': ''.join(random.choices('ABCDEF0123456789', k=32)),
            'session_id': session_id,
            'device_id': str(uuid.uuid4()),
            'visitor_id': str(random.randint(1000000, 9999999)),
            'user_id': str(random.randint(100000000, 999999999)),
            'client_id': str(uuid.uuid4()),
        }
        cookies.update(session_cookies)
        
        # COOKIES ANALYTICS - Nhiều nhà cung cấp khác nhau
        analytics_cookies = {
            'ec_png_utm': str(uuid.uuid4()),
            'ec_png_client': 'false',
            'ec_png_client_utm': 'null',
            'ec_cache_utm': str(uuid.uuid4()),
            'ec_cache_client': 'false', 
            'ec_cache_client_utm': 'null',
            'ec_etag_client': 'false',
            'ec_etag_utm': str(uuid.uuid4()),
            'ec_etag_client_utm': 'null',
            '_clsk': f'{random.choice(["1kt5hyl", "2mn8kpq", "3po9lrx", "g7wdb4", "1q6ggsm"])}%7C{now_timestamp * 1000}%7C{random.randint(1, 5)}%7C1%7C{random.choice(["x.clarity.ms", "p.clarity.ms", "v.clarity.ms"])}%2Fcollect',
            '_ga_EBK41LH7H5': f'GS1.1.{now_timestamp - random.randint(1, 86400)}.{random.randint(1, 10)}.{random.randint(0, 1)}.{now_timestamp}.{random.randint(1, 99)}.0.0',
            '_ga_KCGG79N4SY': f'GS1.1.{now_timestamp - random.randint(1, 86400)}.{random.randint(1, 5)}.{random.randint(0, 1)}.{now_timestamp}.0.0.0',
            'uid': str(uuid.uuid4()),
            'client': 'false',
            'client_utm': 'null',
            # Hotjar tracking
            '_hjSessionUser': self._generate_hj_session_user(),
            '_hjSession': self._generate_hj_session(),
            '_hjIncludedInSessionSample': str(random.randint(0, 1)),
            '_hjFirstSeen': '1',
            '_hjAbsoluteSessionInProgress': str(random.randint(0, 1)),
        }
        cookies.update(analytics_cookies)
        
        # COOKIES FRAMEWORK - Laravel, PHP, etc.
        framework_cookies = {
            'XSRF-TOKEN': self._generate_laravel_token(),
            'sessionid': self._generate_laravel_token(),
            'utm_uid': self._generate_laravel_token(),
            'laravel_session': ''.join(random.choices('ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789', k=40)),
            '_token': self._generate_csrf_token(),
        }
        cookies.update(framework_cookies)
        
        # COOKIES ĐỘC QUYỀN CHO TỪNG LOẠI TRANG
        specialized_cookies = {
            # E-commerce
            'cart_token': str(uuid.uuid4()),
            'wishlist_id': str(random.randint(100000, 999999)),
            'recently_viewed': '%7B%7D',  # {}
            'product_data_storage': '%7B%7D',
            'compare_products': 'null',
            
            # Banking/Finance  
            'secure_token': hashlib.sha256(f'{random_id}{now_timestamp}'.encode()).hexdigest()[:32],
            'auth_token': ''.join(random.choices('ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789', k=64)),
            'transaction_id': str(uuid.uuid4()),
            
            # Mobile/App simulation
            'app_version': random.choice(['1.0.0', '1.2.3', '2.1.0', '3.0.1']),
            'device_token': ''.join(random.choices('abcdef0123456789', k=64)),
            'push_token': '',
            'install_id': str(uuid.uuid4()),
        }
        cookies.update(specialized_cookies)
        
        return cookies
    
    def _generate_laravel_token(self):
        """Generate realistic Laravel-style encrypted token"""
        # Simulate Laravel's encrypted cookie structure
        iv_part = ''.join(random.choices('ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/=', k=24))
        value_part = ''.join(random.choices('ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/=', k=180))
        mac_part = ''.join(random.choices('abcdef0123456789', k=64))
        
        token_data = {
            'iv': iv_part,
            'value': value_part,
            'mac': mac_part,
            'tag': ''
        }
        
        # URL encode the JSON
        token_json = json.dumps(token_data, separators=(',', ':'))
        return urllib.parse.quote(token_json, safe='')
    
    def auto_detect_domain(self, url):
        """Tự động nhận biết domain từ URL"""
        try:
            from urllib.parse import urlparse
            parsed = urlparse(url)
            domain = parsed.netloc
            # Loại bỏ subdomain để match với config
            domain_parts = domain.split('.')
            if len(domain_parts) > 2:
                domain = '.'.join(domain_parts[-2:])
            return domain
        except:
            return None
    
    def generate_domain_specific_headers(self, url=None, domain=None):
        """Generate headers theo domain cụ thể"""
        if url:
            domain = self.auto_detect_domain(url)
        
        # Get base headers
        headers = self.generate_realistic_headers()
        
        # Apply domain-specific configurations
        if domain in self.domain_configs:
            config = self.domain_configs[domain]
            
            # Set specific content-type
            if 'content_type' in config:
                headers['content-type'] = config['content_type']
            
            # Add required headers for this domain
            if 'required_headers' in config:
                for req_header in config['required_headers']:
                    if req_header == 'authority':
                        headers['authority'] = domain
                    elif req_header == 'origin':
                        headers['origin'] = f'https://{domain}'
                    elif req_header == 'referer':
                        headers['referer'] = f'https://{domain}/'
                    elif req_header == 'product':
                        headers['product'] = 'VIETTELPAY'
                    elif req_header == 'authority-party':
                        headers['authority-party'] = 'APP'
                    elif req_header == 'channel':
                        headers['channel'] = 'APP'
                    elif req_header == 'type-os':
                        headers['type-os'] = 'android'
                    elif req_header == 'x-did':
                        headers['x-did'] = 'ABF6AD8B2ACE7D0E'
        
        return headers
    
    def generate_domain_specific_cookies(self, url=None, domain=None):
        """Generate cookies theo domain cụ thể"""
        if url:
            domain = self.auto_detect_domain(url)
        
        # Get base cookies
        cookies = self.generate_realistic_cookies()
        
        # Apply domain-specific cookie requirements
        if domain in self.domain_configs:
            config = self.domain_configs[domain]
            
            if 'required_cookies' in config:
                for req_cookie in config['required_cookies']:
                    if req_cookie not in cookies:
                        if req_cookie == '_cabinet_key':
                            cookies[req_cookie] = self._generate_cabinet_key()
                        elif req_cookie in ['XSRF-TOKEN', 'sessionid', 'utm_uid']:
                            cookies[req_cookie] = self._generate_laravel_token()
        
        return cookies
    
    def _generate_cabinet_key(self):
        """Generate cabinet key cho takomo"""
        import base64
        data = f"SFMyNTY.g3QAAAACbQAAABBvdHBfbG9naW5fcGFzc2VkZAAFZmFsc2VtAAAABXBob25lbQAAAAs4NDM5NTI3MTQwMg"
        return data + "." + ''.join(random.choices('ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_', k=43))
    
    def _generate_cf_bm(self):
        """Generate Cloudflare __cf_bm cookie"""
        return ''.join(random.choices('ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_', k=43)) + f'-{int(time.time())}-0-1-{random.randint(100000000, 999999999)}'
    
    def _generate_cf_clearance(self):
        """Generate Cloudflare clearance cookie"""
        return ''.join(random.choices('ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_', k=32)) + f'-{int(time.time())}-0-{random.randint(1, 3)}-' + ''.join(random.choices('abcdef0123456789', k=8)) + '.' + ''.join(random.choices('abcdef0123456789', k=8)) + '.' + ''.join(random.choices('abcdef0123456789', k=8)) + f'-0.2.{int(time.time())}'
    
    def _generate_cfuvid(self):
        """Generate Cloudflare _cfuvid cookie"""
        return ''.join(random.choices('ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_', k=43)) + f'-{int(time.time() * 1000)}-0-604800000'
    
    def _generate_gcl_id(self):
        """Generate Google GCL ID"""
        return 'CjwKCAjw' + ''.join(random.choices('ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_', k=60))
    
    def _generate_hj_session_user(self):
        """Generate Hotjar session user"""
        import base64
        data = {
            "id": str(uuid.uuid4()),
            "created": int(time.time() * 1000),
            "existing": random.choice([True, False])
        }
        json_str = json.dumps(data, separators=(',', ':'))
        return base64.b64encode(json_str.encode()).decode()
    
    def _generate_hj_session(self):
        """Generate Hotjar session"""
        import base64
        data = {
            "id": str(uuid.uuid4()),
            "created": int(time.time() * 1000),
            "inSample": random.choice([True, False])
        }
        json_str = json.dumps(data, separators=(',', ':'))
        return base64.b64encode(json_str.encode()).decode()
    
    def generate_realistic_headers(self):
        """Generate super realistic headers - TĂNG CƯỜNG BẢO VỆ ẨN DANH"""
        user_agent = random.choice(self.user_agents)
        accept_language = random.choice(self.accept_languages)
        platform_name, platform_detail, sec_platform = random.choice(self.platforms)
        chrome_version = "126"  # Default
        if "Chrome/" in user_agent:
            try:
                chrome_part = user_agent.split("Chrome/")[1].split()[0].split(".")[0]
                chrome_version = chrome_part
            except:
                chrome_version = str(random.randint(120, 126))
        
        # Generate sec-ch-ua based on user agent
        if "Chrome" in user_agent and "Edg" not in user_agent:
            sec_ch_ua = f'"Not/A)Brand";v="8", "Chromium";v="{chrome_version}", "Google Chrome";v="{chrome_version}"'
        elif "Edg" in user_agent:
            sec_ch_ua = f'"Not/A)Brand";v="8", "Chromium";v="{chrome_version}", "Microsoft Edge";v="{chrome_version}"'
        elif "Firefox" in user_agent:
            sec_ch_ua = '"Firefox";v="121"'
        else:
            sec_ch_ua = f'"Not/A)Brand";v="8", "Chromium";v="{chrome_version}"'
        
        # HEADERS CƠ BẢN - Luôn có
        headers = {
            'accept': random.choice([
                '*/*',
                'application/json, text/plain, */*',
                'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
                'application/json, text/javascript, */*; q=0.01'
            ]),
            'accept-language': accept_language,
            'cache-control': random.choice([
                'no-cache',
                'no-store', 
                'max-age=0',
                'no-cache, no-store, must-revalidate'
            ]),
            'content-type': 'application/x-www-form-urlencoded; charset=UTF-8',
            'pragma': 'no-cache',
            'priority': random.choice(['u=1, i', 'u=0, i', 'u=2, i']),
            'referer': '',
            'sec-ch-ua': sec_ch_ua,
            'sec-ch-ua-mobile': '?0',
            'sec-ch-ua-platform': sec_platform,
            'sec-fetch-dest': random.choice(['empty', 'document', 'script']),
            'sec-fetch-mode': random.choice(['cors', 'navigate', 'same-origin']),
            'sec-fetch-site': 'same-origin',
            'user-agent': user_agent,
            'x-requested-with': 'XMLHttpRequest',
        }
        
        # HEADERS BẢO VỆ - Tấm chắn ẩn danh
        defensive_headers = {
            'dnt': random.choice(['1', '0']),
            'upgrade-insecure-requests': '1',
            'accept-encoding': random.choice([
                'gzip, deflate, br',
                'gzip, deflate',
                'gzip, deflate, br, zstd'
            ]),
            'connection': random.choice(['keep-alive', 'close']),
            # IP masking headers
            'x-forwarded-for': self._generate_fake_ip(),
            'x-real-ip': self._generate_fake_ip(),
            'x-client-ip': self._generate_fake_ip(),
            'x-originating-ip': self._generate_fake_ip(),
            # Device fingerprint headers
            'x-device-id': str(uuid.uuid4()),
            'x-session-id': hashlib.md5(f'{random.randint(1000000, 9999999)}{time.time()}'.encode()).hexdigest(),
            'x-request-signature': hashlib.sha256(f'{time.time()}{random.randint(1000, 9999)}'.encode()).hexdigest()[:32],
            'x-api-version': random.choice(['1.0', '1.1', '2.0', '3.0']),
            'x-client-version': random.choice(['1.0.0', '1.2.3', '2.1.0']),
            'x-app-version': random.choice(['1.0.0', '1.2.3', '2.1.0']),
            'x-platform': platform_name.lower(),
            'x-os-version': random.choice(['10.0', '11.0', '12.0', '13.0', '14.0']),
            'x-device-model': random.choice(['Desktop', 'Mobile', 'Tablet']),
            'x-screen-resolution': f'{random.choice([1920, 1366, 1440, 1536])}x{random.choice([1080, 768, 900, 864])}',
            # Anti-fingerprinting headers
            'x-timezone': random.choice(['+07:00', '+08:00', '+09:00']),
            'x-language': random.choice(['vi-VN', 'en-US', 'zh-CN']),
            'x-currency': random.choice(['VND', 'USD', 'EUR']),
        }
        
        # HEADERS FRAMEWORK-SPECIFIC
        framework_headers = {
            'X-CSRF-TOKEN': self.generate_csrf_token(),
            'X-Requested-With': 'XMLHttpRequest',
            'X-XSRF-TOKEN': self.generate_csrf_token(),
            'authorization': f'Bearer {self._generate_bearer_token()}',
            'x-auth-token': self._generate_auth_token(),
        }
        
        # HEADERS ĐẶC BIỆT CHO MOBILE/APP
        mobile_headers = {
            'product': random.choice(['VIETTELPAY', 'MOMO', 'ZALOPAY']),
            'authority-party': 'APP',
            'channel': random.choice(['APP', 'WEB', 'MOBILE']),
            'type-os': random.choice(['android', 'ios', 'web']),
            'app-version': random.choice(['5.1.4', '6.0.1', '7.2.3']),
            'os-version': random.choice(['10', '11', '12', '13', '14']),
            'imei': 'VTP_' + ''.join(random.choices('ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789', k=32)),
            'x-request-id': time.strftime('%Y%m%d%H%M%S'),
            'device-id': str(uuid.uuid4()),
            'client-id': 'vKyPNd1iWHodQVknxcvZoWz74295wnk8',
            'x-did': 'ABF6AD8B2ACE7D0E',
        }
        
        # Merge tất cả headers với tỷ lệ ngẫu nhiên
        for key, value in defensive_headers.items():
            if random.random() > 0.3:  # 70% chance to include
                headers[key] = value
        
        for key, value in framework_headers.items():
            if random.random() > 0.5:  # 50% chance to include
                headers[key] = value
                
        for key, value in mobile_headers.items():
            if random.random() > 0.7:  # 30% chance to include
                headers[key] = value
        
        return headers
    
    def _generate_fake_ip(self):
        """Generate fake IP address"""
        return f"{random.randint(1, 255)}.{random.randint(1, 255)}.{random.randint(1, 255)}.{random.randint(1, 255)}"
    
    def _generate_bearer_token(self):
        """Generate realistic bearer token"""
        return 'eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.' + ''.join(random.choices('ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789', k=200)) + '.' + ''.join(random.choices('ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_', k=43))
    
    def _generate_auth_token(self):
        """Generate auth token"""
        return ''.join(random.choices('ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789', k=64))
    
    def generate_csrf_token(self):
        """Generate realistic CSRF token"""
        return ''.join(random.choices('ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789', k=40))


# Khởi tạo SuperRandomHeaders global
header_generator = SuperRandomHeaders()
