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
            proxy_file (str): Đường dẫn đến file chứa danh sách proxy
        """
        self.proxy_file = proxy_file
        self.proxies = []
        self.current_proxy_index = 0
        self.lock = threading.Lock()
        self.load_proxies()
    
    def load_proxies(self) -> None:
        """
        Tải danh sách proxy từ file txt
        Format proxy trong file: 
        - ip:port
        - username:password@ip:port
        - http://ip:port
        - http://username:password@ip:port
        """
        try:
            with open(self.proxy_file, 'r', encoding='utf-8') as f:
                lines = f.readlines()
            
            self.proxies = []
            for line in lines:
                line = line.strip()
                if line and not line.startswith('#'):  # Bỏ qua dòng trống và comment
                    proxy = self.format_proxy(line)
                    if proxy:
                        self.proxies.append(proxy)
            
            print(f"Đã tải {len(self.proxies)} proxy từ {self.proxy_file}")
            
        except FileNotFoundError:
            print(f"Không tìm thấy file {self.proxy_file}. Chạy mà không sử dụng proxy.")
            self.proxies = []
        except Exception as e:
            print(f"Lỗi khi tải proxy: {e}")
            self.proxies = []
    
    def format_proxy(self, proxy_string: str) -> Optional[Dict[str, str]]:
        """
        Chuyển đổi chuỗi proxy thành format dict cho requests
        
        Args:
            proxy_string (str): Chuỗi proxy từ file
            
        Returns:
            Dict[str, str]: Dictionary với format {'http': 'proxy_url', 'https': 'proxy_url'}
        """
        try:
            # Nếu đã có protocol
            if proxy_string.startswith(('http://', 'https://', 'socks4://', 'socks5://')):
                return {
                    'http': proxy_string,
                    'https': proxy_string
                }
            
            # Nếu chỉ có ip:port hoặc username:password@ip:port
            if '@' in proxy_string:
                # Format: username:password@ip:port
                auth_part, ip_port = proxy_string.split('@')
                proxy_url = f"http://{auth_part}@{ip_port}"
            else:
                # Format: ip:port
                proxy_url = f"http://{proxy_string}"
            
            return {
                'http': proxy_url,
                'https': proxy_url
            }
            
        except Exception as e:
            print(f"Lỗi format proxy {proxy_string}: {e}")
            return None
    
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
        Test xem proxy có hoạt động không
        
        Args:
            proxy (Dict[str, str]): Dictionary proxy
            timeout (int): Thời gian timeout
            
        Returns:
            bool: True nếu proxy hoạt động, False nếu không
        """
        try:
            response = requests.get(
                'http://httpbin.org/ip', 
                proxies=proxy, 
                timeout=timeout
            )
            return response.status_code == 200
        except:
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

def make_request_with_proxy(method: str, url: str, use_proxy: bool = True, max_retries: int = 3, **kwargs) -> requests.Response:
    """
    Thực hiện HTTP request với proxy tự động và retry logic
    
    Args:
        method (str): HTTP method (GET, POST, PUT, DELETE, etc.)
        url (str): URL để request
        use_proxy (bool): Có sử dụng proxy không
        max_retries (int): Số lần thử lại tối đa
        **kwargs: Các tham số khác cho requests
        
    Returns:
        requests.Response: Response object
    """
    # Thêm timeout mặc định nếu không có
    if 'timeout' not in kwargs:
        kwargs['timeout'] = 30
    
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
    """
    Lấy số lượng proxy hiện có
    
    Returns:
        int: Số lượng proxy
    """
    return len(proxy_manager.proxies)

def set_proxy_file(file_path: str):
    """
    Thay đổi file proxy và tải lại
    
    Args:
        file_path (str): Đường dẫn đến file proxy mới
    """
    proxy_manager.proxy_file = file_path
    proxy_manager.load_proxies()


class SuperRandomHeaders:
    """Generator cho headers và cookies siêu random và realistic"""
    
    def __init__(self):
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
        """Generate realistic cookies"""
        now_timestamp = int(time.time())
        random_id = str(uuid.uuid4())
        session_id = hashlib.md5(f"{random_id}{now_timestamp}".encode()).hexdigest()
        
        # Generate realistic tracking IDs
        fbp = f"fb.1.{now_timestamp - random.randint(86400, 604800)}.{random.randint(100000000000000000, 999999999999999999)}"
        ga_id = f"GA1.2.{random.randint(1000000000, 9999999999)}.{now_timestamp - random.randint(86400, 2592000)}"
        gid = f"GA1.2.{random.randint(100000000, 999999999)}.{now_timestamp - random.randint(0, 86400)}"
        
        cookies = {
            '_fbp': fbp,
            '_gcl_au': f'1.1.{random.randint(100000000, 999999999)}.{now_timestamp - random.randint(1, 86400)}',
            'mousestats_vi': ''.join(random.choices('abcdef0123456789', k=20)),
            '_tt_enable_cookie': '1',
            '_ttp': ''.join(random.choices('ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789', k=27)),
            '_ym_uid': f'{now_timestamp}{random.randint(100000000, 999999999)}',
            '_ym_d': str(now_timestamp - random.randint(0, 86400)),
            '_gid': gid,
            '_clck': f'{random.randint(10000, 99999)}%7C2%7C{random.choice(["fnc", "fnd", "fne"])}%7C0%7C{random.randint(1000, 9999)}',
            '_ym_isad': str(random.randint(1, 2)),
            '__cfruid': hashlib.sha1(f'{session_id}{now_timestamp}'.encode()).hexdigest()[:32] + f'-{now_timestamp}',
            '_ym_visorc': random.choice(['w', 'b']),
            '_ga': ga_id,
            'ec_png_utm': str(uuid.uuid4()),
            'ec_png_client': 'false',
            'ec_png_client_utm': 'null',
            'ec_cache_utm': str(uuid.uuid4()),
            'ec_cache_client': 'false', 
            'ec_cache_client_utm': 'null',
            'ec_etag_client': 'false',
            'ec_etag_utm': str(uuid.uuid4()),
            'ec_etag_client_utm': 'null',
            '_clsk': f'{random.choice(["1kt5hyl", "2mn8kpq", "3po9lrx"])}%7C{now_timestamp * 1000}%7C{random.randint(1, 5)}%7C1%7Cx.clarity.ms%2Fcollect',
            '_ga_EBK41LH7H5': f'GS1.1.{now_timestamp - random.randint(1, 86400)}.{random.randint(1, 10)}.{random.randint(0, 1)}.{now_timestamp}.{random.randint(1, 99)}.0.0',
            'uid': str(uuid.uuid4()),
            'client': 'false',
            'client_utm': 'null',
        }
        
        xsrf_token = self._generate_laravel_token()
        session_token = self._generate_laravel_token()
        utm_token = self._generate_laravel_token()
        
        cookies.update({
            'XSRF-TOKEN': xsrf_token,
            'sessionid': session_token,
            'utm_uid': utm_token
        })
        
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
    
    def generate_realistic_headers(self, target_url='https://vietloan.vn'):
        """Generate super realistic headers"""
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
        
        headers = {
            'accept': random.choice([
                '*/*',
                'application/json, text/plain, */*',
                'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8'
            ]),
            'accept-language': accept_language,
            'cache-control': random.choice([
                'no-cache',
                'no-store',
                'max-age=0',
                'no-cache, no-store, must-revalidate'
            ]),
            'content-type': 'application/x-www-form-urlencoded; charset=UTF-8',
            'origin': 'https://vietloan.vn',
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
        
        # Thêm random headers để tăng tính realistic
        optional_headers = {
            'dnt': random.choice(['1', '0']),
            'upgrade-insecure-requests': '1',
            'accept-encoding': random.choice([
                'gzip, deflate, br',
                'gzip, deflate',
                'gzip, deflate, br, zstd'
            ]),
            'connection': random.choice(['keep-alive', 'close']),
        }
        
        # Randomly add some optional headers
        for key, value in optional_headers.items():
            if random.random() > 0.3:  # 70% chance to include
                headers[key] = value
        
        return headers
    
    def generate_csrf_token(self):
        """Generate realistic CSRF token"""
        return ''.join(random.choices('ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789', k=40))


# Khởi tạo SuperRandomHeaders global
header_generator = SuperRandomHeaders()

# Helper functions that were missing
def generate_random_name():
    names = ["Nguyen Van A", "Le Thi B", "Tran Van C", "Pham Thi D", "Hoang Van E"]
    return random.choice(names)

def generate_random_user_agent():
    return header_generator.user_agents[random.randint(0, len(header_generator.user_agents) - 1)]

def generate_signature_timestamp():
    return str(int(time.time()))

def generate_device_id():
    return ''.join(random.choices(string.ascii_letters + string.digits, k=16))

def generate_random_email():
    domains = ["gmail.com", "yahoo.com", "outlook.com"]
    name = ''.join(random.choices(string.ascii_lowercase, k=8))
    return f"{name}@{random.choice(domains)}"

def generate_random_birthday():
    year = random.randint(1980, 2000)
    month = random.randint(1, 12)
    day = random.randint(1, 28)
    return f"{day:02d}/{month:02d}/{year}"

def generate_random_password():
    return ''.join(random.choices(string.ascii_letters + string.digits, k=12))

def generate_store_token():
    return ''.join(random.choices(string.ascii_letters + string.digits, k=32))

def generate_random_preferences():
    return {"theme": "default", "notifications": True}