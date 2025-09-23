import requests
import random
import threading
import time
from typing import List, Dict, Optional
from colorama import Fore, Style, init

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