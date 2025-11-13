import time
import ssl
import socket
import gc
import ubinascii
import uasyncio as asyncio
from utils.logger_config import setup_logger
from utils.wifi_handler import WiFiHandler
from utils.config_handler import ConfigHandler

class EmailHandler:
    def __init__(self, wifi_handler=None, debug_mode=None):
        self.logger = setup_logger('email_handler')
        self.config_handler = ConfigHandler()
        self.debug_mode = self.config_handler.get('debug_mode', False) if debug_mode is None else debug_mode
        self.wifi = wifi_handler if wifi_handler is not None else WiFiHandler(self.debug_mode)
        
        # Load email configuration
        try:
            email_config = self.config_handler.get('email_config', {})
            self.from_email = email_config.get('from_email')
            self.app_password = email_config.get('app_password')
            self.recipients = email_config.get('recipients', [])
            
            if not self.from_email or not self.app_password:
                raise ValueError("Email credentials not configured")
            if not self.recipients:
                raise ValueError("No email recipients configured")
                
        except Exception as e:
            self.logger.error(f"Failed to load email configuration: {str(e)}")
            raise
    
    def initialize(self):
        """Initialize email handler and ensure WiFi connection."""
        try:
            return self.wifi.initialize()
        except Exception as e:
            self.logger.error(f"Error during email initialization: {str(e)}")
            return False
    
    async def send_email(self, subject, body, recipients=None):
        """
        Send an email with the given subject and body.
        
        Args:
            subject: Email subject line
            body: Email body content
            recipients: Optional list of specific recipient dicts to send to.
                      If None, sends to all configured recipients.
        """
        try:
            if not self.wifi.is_connected():
                self.logger.error("WiFi not connected")
                return False
            
            # Use specified recipients or all configured recipients
            target_recipients = recipients if recipients is not None else self.recipients
            
            # Track success for each recipient
            all_succeeded = True
            for recipient in target_recipients:
                try:
                    # Add recipient name to personalized subject if available
                    personalized_subject = f"{subject} - {recipient['name']}" if recipient.get('name') else subject
                    
                    success = await self._send_email_smtp(
                        to_email=recipient['email'],
                        subject=personalized_subject,
                        body=body
                    )
                    
                    if success:
                        self.logger.info(f"Email sent successfully to {recipient['email']}")
                    else:
                        self.logger.error(f"Failed to send email to {recipient['email']}")
                        all_succeeded = False
                        
                except Exception as e:
                    self.logger.error(f"Error sending email to {recipient['email']}: {str(e)}")
                    all_succeeded = False
            
            return all_succeeded
            
        except Exception as e:
            self.logger.error(f"Error in send_email: {str(e)}")
            return False
            
    def _check_smtp_response(self, ssl_socket, expected_code, command_name):
        """Check SMTP response code and handle errors.
        
        Args:
            ssl_socket: SSL socket to read response from
            expected_code: Expected SMTP response code
            command_name: Name of the command for error messages
            
        Returns:
            str: Server response if successful
            
        Raises:
            Exception: If response code doesn't match expected
        """
        resp = ssl_socket.readline().decode()
        self.logger.debug(f"Server: {resp}")
        if resp[:3] != str(expected_code):
            raise Exception(f'{command_name}: Expected {expected_code}, got {resp[:3]}')
        return resp

    def _send_command(self, ssl_socket, command, expected_code, command_name):
        """Send SMTP command and verify response.
        
        Args:
            ssl_socket: SSL socket to send command to
            command: Command to send (bytes)
            expected_code: Expected response code
            command_name: Name of the command for error messages
        """
        ssl_socket.write(command)
        return self._check_smtp_response(ssl_socket, expected_code, command_name)

    def _create_ssl_connection(self):
        """Create a fresh SSL connection to SMTP server using implicit SSL on port 465.
        
        This method creates a new socket and immediately wraps it with SSL.
        This is implicit SSL (SMTPS), NOT STARTTLS on port 587.
        
        Returns:
            tuple: (socket, ssl_socket) if successful
            
        Raises:
            Exception: If connection fails
        """
        # Create new socket (not reused from previous connections)
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(10)  # 10 second timeout
        
        self.logger.debug("Connecting to smtp.gmail.com:465...")
        addr = socket.getaddrinfo("smtp.gmail.com", 465)[0][-1]
        s.connect(addr)
        
        # Immediately wrap with SSL (implicit SSL/SMTPS)
        self.logger.debug("Establishing SSL connection...")
        return s, ssl.wrap_socket(s)

    async def _send_email_smtp(self, to_email, subject, body):
        """
        Send an email using SMTP with SSL.
        
        Creates a fresh SSL connection on port 465 for each email send.
        Does NOT use connection pooling or persistent connections.
        
        Args:
            to_email: Recipient email address
            subject: Email subject
            body: Email body content
            
        Returns:
            bool: True if email was sent successfully, False otherwise
        """
        if not self.wifi.is_connected():
            self.logger.error("No WiFi connection!")
            return False
            
        # Initialize local socket variables (not instance variables)
        # This ensures a fresh connection is created for each email
        s = None
        ss = None
        try:
            # Clean up memory before sending
            gc.collect()
            
            # Establish fresh SSL connection (port 465, implicit SSL)
            s, ss = self._create_ssl_connection()
            await asyncio.sleep(0)  # Yield control after connection
            
            # Server greeting
            self._check_smtp_response(ss, '220', 'Greeting')
            await asyncio.sleep(0)  # Yield control
            
            # SMTP Handshake
            self._send_command(ss, b'HELO ESP32\r\n', '250', 'HELO')
            await asyncio.sleep(0)  # Yield control
            self._send_command(ss, b'AUTH LOGIN\r\n', '334', 'AUTH')
            await asyncio.sleep(0)  # Yield control
            
            # Authentication
            username_b64 = ubinascii.b2a_base64(self.from_email.encode())[:-1]
            self._send_command(ss, username_b64 + b'\r\n', '334', 'Username')
            await asyncio.sleep(0)  # Yield control
            
            password_b64 = ubinascii.b2a_base64(self.app_password.encode())[:-1]
            self._send_command(ss, password_b64 + b'\r\n', '235', 'Password')
            await asyncio.sleep(0)  # Yield control
            
            # Mail transaction
            self._send_command(ss, f'MAIL FROM:<{self.from_email}>\r\n'.encode(), '250', 'MAIL FROM')
            await asyncio.sleep(0)  # Yield control
            self._send_command(ss, f'RCPT TO:<{to_email}>\r\n'.encode(), '250', 'RCPT TO')
            await asyncio.sleep(0)  # Yield control
            self._send_command(ss, b'DATA\r\n', '354', 'DATA')
            await asyncio.sleep(0)  # Yield control
            
            # Send email content
            message = (
                f"From: {self.from_email}\r\n"
                f"To: {to_email}\r\n"
                f"Subject: {subject}\r\n\r\n"
                f"{body}\r\n"
                ".\r\n"
            )
            self._send_command(ss, message.encode(), '250', 'Message')
            await asyncio.sleep(0)  # Yield control
            
            # Clean exit - close connection immediately (no connection reuse)
            ss.write(b'QUIT\r\n')
            ss.close()
            s.close()
            
            self.logger.info("Email sent successfully!")
            return True
            
        except Exception as e:
            self.logger.error(f"Failed to send email. Error: {str(e)}")
            # Clean up sockets
            for sock in [ss, s]:
                try:
                    if sock:
                        sock.close()
                except Exception as close_error:
                    self.logger.debug(f"Error closing socket: {str(close_error)}")
            # Clean up memory after failure
            gc.collect()
            return False
    
    async def send_alert_email(self):
        """Send an alert email."""
        try:
            subject = "ALERT - HomeSensor"
            body = ""
            return await self.send_email(subject, body)
            
        except Exception as e:
            self.logger.error(f"Error sending alert email: {str(e)}")
            return False
    
    async def send_reed_alert_email(self):
        """Send a reed switch alert email."""
        try:
            subject = "ALERT - Reed Switch Triggered"
            body = "The reed switch on your HomeSensor device has been triggered.\nThe door/window may have been opened."
            return await self.send_email(subject, body)
            
        except Exception as e:
            self.logger.error(f"Error sending reed switch alert email: {str(e)}")
            return False
    
    async def send_accelerometer_alert_email(self):
        """Send an accelerometer alert email."""
        try:
            subject = "ALERT - Motion Detected"
            body = "Motion has been detected by the accelerometer on your HomeSensor device.\nAcceleration thresholds have been exceeded."
            return await self.send_email(subject, body)
            
        except Exception as e:
            self.logger.error(f"Error sending accelerometer alert email: {str(e)}")
            return False