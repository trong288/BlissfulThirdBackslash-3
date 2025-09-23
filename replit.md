# Overview

This is a Python-based web scraping and automation tool that appears to focus on making HTTP requests to Vietnamese telecom services (specifically Viettel). The application implements a sophisticated proxy management system to handle multiple concurrent requests while avoiding rate limiting and IP blocking. The tool is designed for bulk operations, likely for testing or data collection purposes.

# User Preferences

Preferred communication style: Simple, everyday language.

# System Architecture

## Core Application Structure
The system follows a modular design with three main components:
- **main.py**: Primary application logic containing request handlers and business logic for interacting with Viettel services
- **uavip.py**: Proxy management module that handles proxy rotation, load balancing, and request routing
- **proxy.txt**: Configuration file containing proxy server details

## Proxy Management System
The application implements a robust proxy rotation system through the `ProxyManager` class:
- **Automatic Proxy Rotation**: Cycles through available proxies to distribute load and avoid detection
- **Multiple Proxy Formats**: Supports various proxy configurations including basic IP:port, authenticated proxies, and different protocols
- **Thread-Safe Operations**: Uses threading locks to ensure safe concurrent access to proxy resources
- **Failure Handling**: Includes retry mechanisms and proxy validation

## Request Handling Architecture
The system uses a concurrent request processing model:
- **ThreadPoolExecutor**: Enables parallel processing of multiple requests
- **Session Management**: Maintains HTTP sessions with appropriate headers and cookies
- **Retry Strategy**: Implements automatic retry logic with exponential backoff
- **Request Customization**: Supports different HTTP methods (GET, POST, OPTIONS) with proxy integration

## Error Handling and Resilience
- **Connection Pooling**: Uses HTTP adapters for efficient connection reuse
- **SSL Verification Bypass**: Disables SSL warnings for testing environments
- **Graceful Degradation**: Falls back to direct connections when proxies are unavailable
- **Resource Cleanup**: Properly manages threading resources and connection pools

## Configuration Management
- **File-Based Configuration**: Uses text files for proxy configuration with support for comments and formatting
- **Dynamic Reloading**: Supports runtime proxy list updates without application restart
- **Flexible Proxy Formats**: Accommodates various proxy server configurations and authentication methods

# External Dependencies

## Python Libraries
- **requests**: Primary HTTP client library for making web requests
- **colorama**: Terminal color output for enhanced user interface
- **urllib3**: Low-level HTTP client with advanced connection pooling
- **concurrent.futures**: Built-in library for parallel task execution
- **threading**: Standard library for thread management and synchronization

## Network Infrastructure
- **Proxy Servers**: External proxy services for IP rotation and anonymization
- **Target Services**: Viettel Vietnam telecom API endpoints
- **HTTP/HTTPS Protocols**: Standard web communication protocols

## Configuration Files
- **proxy.txt**: Text-based proxy server configuration with support for multiple formats
- **Session Management**: Cookie and header management for maintaining service sessions

## System Requirements
- **Python 3.x**: Modern Python runtime environment
- **Network Connectivity**: Stable internet connection for proxy and target service access
- **File System Access**: Read/write permissions for configuration files and logging