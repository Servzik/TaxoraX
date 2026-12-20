"""One atomic authenticated encrypted file. No plaintext database or journal."""
from pathlib import Path
from threading import RLock
import base64, json, os
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt
from cryptography.exceptions import InvalidTag

MAGIC=b'ITR-LOCAL-VAULT-v1\n'


class Vault:
    def __init__(self,path):
        self.path=Path(path)
        self.key=None
        self.salt=None
        self.data=None
        self.mutex=RLock()

    @property
    def unlocked(self): return self.key is not None

    @staticmethod
    def derive(passphrase,salt):
        return Scrypt(salt=salt,length=32,n=2**15,r=8,p=1).derive(passphrase.encode('utf-8'))

    def create(self,passphrase):
        with self.mutex:
            if self.path.exists(): raise ValueError('A vault already exists. Unlock it instead.')
            if len(passphrase)<12: raise ValueError('Use a passphrase of at least 12 characters.')
            self.salt=os.urandom(16)
            self.key=self.derive(passphrase,self.salt)
            self.data={'version':1,'returns':[],'documents':[]}
            self.save()

    def unlock(self,passphrase):
        with self.mutex:
            raw=self.path.read_bytes()
            if not raw.startswith(MAGIC) or len(raw)<len(MAGIC)+44: raise ValueError('Invalid vault format')
            start=len(MAGIC); salt=raw[start:start+16]; nonce=raw[start+16:start+28]
            key=self.derive(passphrase,salt)
            try:
                decoded=AESGCM(key).decrypt(nonce,raw[start+28:],MAGIC+salt)
                data=json.loads(decoded)
                if data.get('version')!=1 or not isinstance(data.get('returns'),list): raise ValueError('Invalid vault content')
            except (InvalidTag,ValueError,KeyError):
                raise ValueError('Could not unlock: wrong passphrase or damaged vault.') from None
            self.key,self.salt,self.data=key,salt,data

    def save(self):
        with self.mutex:
            if not self.unlocked: raise ValueError('Vault is locked')
            self.path.parent.mkdir(parents=True,exist_ok=True)
            nonce=os.urandom(12)
            payload=json.dumps(self.data,ensure_ascii=False,separators=(',',':')).encode('utf-8')
            ciphertext=AESGCM(self.key).encrypt(nonce,payload,MAGIC+self.salt)
            tmp=self.path.with_suffix('.tmp')
            try:
                with open(tmp,'wb') as f:
                    f.write(MAGIC+self.salt+nonce+ciphertext)
                    f.flush(); os.fsync(f.fileno())
                os.replace(tmp,self.path)
            finally:
                if tmp.exists(): tmp.unlink()

    def lock(self):
        with self.mutex:
            self.data=None; self.key=None; self.salt=None

    def backup(self):
        with self.mutex:
            if self.unlocked: self.save()
            return self.path.read_bytes()

    def wipe(self):
        with self.mutex:
            self.lock()
            if self.path.exists(): self.path.unlink()

