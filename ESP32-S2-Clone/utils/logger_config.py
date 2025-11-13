import time

class Logger:
    _instances = {}
    
    def __new__(cls, name):
        if name not in cls._instances:
            cls._instances[name] = super().__new__(cls)
            cls._instances[name].name = name
            cls._instances[name]._initialized = False
        return cls._instances[name]
    
    def __init__(self, name):
        if not hasattr(self, '_initialized') or not self._initialized:
            self.name = name
            self._initialized = True
    
    def _log(self, level, message):
        timestamp = get_timestamp()
        print(f"[{timestamp}] {level} - {self.name}: {message}")
    
    def info(self, message):
        self._log("INFO", message)
    
    def error(self, message):
        self._log("ERROR", message)
    
    def critical(self, message):
        self._log("CRITICAL", message)
    
    def debug(self, message):
        self._log("DEBUG", message)
    
    def warning(self, message):
        self._log("WARNING", message)

def setup_logger(name):
    return Logger(name)

def get_timestamp():
    # Format: YYYY-MM-DD HH:MM:SS
    t = time.localtime()
    return "{:04d}-{:02d}-{:02d} {:02d}:{:02d}:{:02d}".format(
        t[0], t[1], t[2],  # Year, month, day
        t[3], t[4], t[5]   # Hour, minute, second
    )
