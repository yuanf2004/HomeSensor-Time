import time
import ssl
import socket
import ubinascii
from utils.config_handler import ConfigHandler
from utils.logger_config import setup_logger
from utils.wifi_handler import WiFiHandler
# UNTESTED
class EmailReader:
    def __init__(self, debug_mode=False):
        self.logger = setup_logger('email_reader')
        self.config_handler = ConfigHandler()
        self.debug_mode = debug_mode
        self.wifi = WiFiHandler(debug_mode)
        
        # Load email configuration
        try:
            email_config = self.config_handler.get('email_config', {})
            self.email = email_config.get('from_email')
            self.app_password = email_config.get('app_password')
            
            if not self.email or not self.app_password:
                raise ValueError("Email credentials not configured")
                
        except Exception as e:
            self.logger.error(f"Failed to load email configuration: {str(e)}")
            raise
    
    def initialize(self):
        """Initialize WiFi connection."""
        try:
            return self.wifi.initialize()
        except Exception as e:
            self.logger.error(f"Error during initialization: {str(e)}")
            return False
    
    def _send_command(self, ssl_socket, command, command_name=""):
        """Send IMAP command and get response."""
        if self.debug_mode:
            self.logger.debug(f"Sending: {command.decode() if isinstance(command, bytes) else command}")
        
        ssl_socket.write(command if isinstance(command, bytes) else command.encode())
        
        # Read response (IMAP responses can be multi-line)
        response = b""
        while True:
            line = ssl_socket.readline()
            response += line
            if not line or line.startswith(b'A') or line.startswith(b'*'):
                # Check if this is the completion line
                if line.startswith(b'A'):
                    break
        
        if self.debug_mode:
            self.logger.debug(f"Response: {response.decode()}")
        
        return response.decode()
    
    def read_emails(self, num_emails=5):
        """Read recent emails from inbox using IMAP."""
        if not self.wifi.is_connected():
            self.logger.error("WiFi not connected")
            return None
        
        s = None
        ss = None
        try:
            # Connect to Gmail IMAP server
            self.logger.info("Connecting to imap.gmail.com:993...")
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s.settimeout(15)
            
            addr = socket.getaddrinfo("imap.gmail.com", 993)[0][-1]
            s.connect(addr)
            
            # Wrap with SSL
            self.logger.info("Establishing SSL connection...")
            ss = ssl.wrap_socket(s)
            
            # Read greeting
            greeting = ss.readline()
            self.logger.info(f"Server greeting: {greeting.decode()}")
            
            # Login
            self.logger.info("Authenticating...")
            login_cmd = f'A001 LOGIN "{self.email}" "{self.app_password}"\r\n'
            response = self._send_command(ss, login_cmd, "LOGIN")
            
            if 'A001 OK' not in response:
                raise Exception(f"Login failed: {response}")
            
            self.logger.info("Login successful")
            
            # Select INBOX
            self.logger.info("Selecting INBOX...")
            response = self._send_command(ss, b'A002 SELECT INBOX\r\n', "SELECT")
            
            if 'A002 OK' not in response:
                raise Exception(f"SELECT INBOX failed: {response}")
            
            # Parse message count
            message_count = 0
            for line in response.split('\n'):
                if 'EXISTS' in line:
                    message_count = int(line.split()[1])
                    break
            
            self.logger.info(f"Total messages in inbox: {message_count}")
            
            # Fetch recent emails
            emails = []
            start_msg = max(1, message_count - num_emails + 1)
            
            for msg_num in range(start_msg, message_count + 1):
                self.logger.info(f"Fetching message {msg_num}...")
                
                # Fetch envelope (sender, subject, date) and body
                fetch_cmd = f'A{msg_num+2} FETCH {msg_num} (ENVELOPE BODY[TEXT])\r\n'
                response = self._send_command(ss, fetch_cmd, "FETCH")
                
                # Parse email data
                email_data = {
                    'message_number': msg_num,
                    'date': None,
                    'subject': None,
                    'from': None,
                    'body': None
                }
                
                # Extract basic info from response
                lines = response.split('\n')
                for i, line in enumerate(lines):
                    if 'ENVELOPE' in line:
                        # Parse ENVELOPE format
                        # ENVELOPE format: (date subject from sender reply-to to cc bcc in-reply-to message-id)
                        try:
                            # Extract date (first quoted string after ENVELOPE)
                            date_start = line.find('ENVELOPE (') + 10
                            if date_start > 9:
                                date_end = line.find('"', date_start + 1)
                                email_data['date'] = line[date_start+1:date_end] if date_start < date_end else None
                            
                            # Extract subject (second quoted string)
                            subj_start = line.find('"', date_end + 1) if date_end > 0 else -1
                            if subj_start > 0:
                                subj_end = line.find('"', subj_start + 1)
                                email_data['subject'] = line[subj_start+1:subj_end] if subj_start < subj_end else None
                            
                            # Extract from email (looking for pattern "mailbox" "host")
                            # Format: ((NIL NIL "mailbox" "host"))
                            from_match_idx = line.find('((NIL NIL "')
                            if from_match_idx > 0:
                                mailbox_start = from_match_idx + 11
                                mailbox_end = line.find('"', mailbox_start)
                                mailbox = line[mailbox_start:mailbox_end]
                                
                                host_start = line.find('"', mailbox_end + 1) + 1
                                host_end = line.find('"', host_start)
                                host = line[host_start:host_end]
                                
                                email_data['from'] = f"{mailbox}@{host}"
                        except Exception as e:
                            if self.debug_mode:
                                self.logger.debug(f"Error parsing envelope: {e}")
                    
                    if 'BODY[TEXT]' in line:
                        # Body content starts on next lines
                        body_lines = []
                        for j in range(i+1, len(lines)):
                            if lines[j].startswith('A') or lines[j].strip() == ')':
                                break
                            body_lines.append(lines[j])
                        email_data['body'] = '\n'.join(body_lines).strip()
                
                emails.append(email_data)
            
            # Logout
            self.logger.info("Logging out...")
            self._send_command(ss, b'A999 LOGOUT\r\n', "LOGOUT")
            
            # Close connections
            ss.close()
            s.close()
            
            return emails
            
        except Exception as e:
            self.logger.error(f"Error reading emails: {str(e)}")
            # Clean up sockets
            for sock in [ss, s]:
                try:
                    if sock:
                        sock.close()
                except Exception:
                    pass
            return None

def test_read_emails():
    """Test email reading functionality."""
    logger = setup_logger('email_read_test')
    logger.info("Starting email read test")
    
    try:
        # Initialize email reader
        reader = EmailReader(debug_mode=True)
        logger.info("Email reader initialized")
        
        # Initialize WiFi connection
        if not reader.initialize():
            logger.error("Failed to initialize WiFi connection")
            return False
        
        logger.info("WiFi connection established")
        time.sleep(1)
        
        # Read emails
        logger.info("Reading emails...")
        emails = reader.read_emails(num_emails=5)
        
        if emails is None:
            logger.error("Failed to read emails")
            return False
        
        # Print emails to console
        print("\n" + "="*80)
        print(" "*25 + "INBOX - LAST 5 EMAILS")
        print("="*80)
        
        for i, email in enumerate(emails, 1):
            print(f"\n📧 EMAIL {i} (Message #{email['message_number']})")
            print("-" * 80)
            print(f"FROM:    {email.get('from', 'Unknown')}")
            print(f"DATE:    {email.get('date', 'Unknown')}")
            print(f"SUBJECT: {email.get('subject', 'No Subject')}")
            print(f"\nMESSAGE:")
            print("-" * 80)
            
            body = email.get('body', 'No body content')
            print(body)
            print("="*80)
        
        print(f"\n✓ Total emails retrieved: {len(emails)}\n")
        
        return True
        
    except Exception as e:
        logger.error(f"Error during email read test: {str(e)}")
        import sys
        sys.print_exception(e)
        return False

# Main execution
test_read_emails()