import json
from utils.logger_config import setup_logger

class ConfigHandler:
    _instance = None
    _initialized = False
    
    def __new__(cls, *args, **kwargs):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance
    
    def __init__(self):
        """Initialize configuration handler."""
        if not self._initialized:
            self.logger = setup_logger('config_handler')
            self.config = None
            self._initialized = True
            self.load_config()
    
    def load_config(self):
        """Load configuration from file."""
        try:
            with open('configuration.json', 'r') as f:
                self.config = json.load(f)
            self.logger.info("Configuration loaded successfully!")
            self.logger.info(self.config)
        except Exception as e:
            self.logger.error(f"Failed to load configuration: {str(e)}")
            raise
    
    def reload_config(self):
        """Reload configuration from file."""
        try:
            old_config = self.config
            with open('configuration.json', 'r') as f:
                self.config = json.load(f)
            self.logger.info("Configuration reloaded successfully")
            return True
        except Exception as e:
            self.logger.error(f"Failed to reload configuration: {str(e)}")
            self.config = old_config  # Restore old config on failure
            return False
    
    def get_config(self):
        """Get the entire configuration dictionary."""
        return self.config
    
    def get(self, key, default=None):
        """Get a configuration value by key.
        
        Args:
            key: Configuration key to retrieve
            default: Default value if key doesn't exist
            
        Returns:
            Configuration value or default
        """
        return self.config.get(key, default)
    
    def __getitem__(self, key):
        """Allow dictionary-style access to configuration values.
        
        Args:
            key: Configuration key to retrieve
            
        Returns:
            Configuration value
            
        Raises:
            KeyError: If key doesn't exist in configuration
        """
        return self.config[key]
    
    def __contains__(self, key):
        """Check if a key exists in the configuration.
        
        Args:
            key: Configuration key to check
            
        Returns:
            bool: True if key exists, False otherwise
        """
        return key in self.config
