# client.py
import requests
import threading
import time
import os
import sys
from getpass import getpass

# --- Konfiguráció ---
SERVER_URL = "http://localhost:5000"

# --- Színek a szebb kimenethez ---
class bcolors:
    HEADER = '\033[95m'
    OKBLUE = '\033[94m'
    OKCYAN = '\033[96m'
    OKGREEN = '\033[92m'
    WARNING = '\033[93m'
    FAIL = '\033[91m'
    ENDC = '\033[0m'
    BOLD = '\033[1m'
    UNDERLINE = '\033[4m'

class ChatClient:
    def __init__(self, base_url):
        self.base_url = base_url
        self.token = None
        self.username = None
        self.current_room_id = None
        self.last_message_id = 0
        self.polling_active = False

    def _print_error(self, msg):
        print(f"{bcolors.FAIL}[HIBA] {msg}{bcolors.ENDC}")

    def _print_success(self, msg):
        print(f"{bcolors.OKGREEN}[SIKER] {msg}{bcolors.ENDC}")

    def _print_info(self, msg):
        print(f"{bcolors.OKCYAN}[INFO] {msg}{bcolors.ENDC}")

    def _get_auth_headers(self):
        if not self.token:
            return {}
        return {"Authorization": f"Bearer {self.token}"}

    def register(self, username, password):
        try:
            response = requests.post(f"{self.base_url}/register", json={"username": username, "password": password})
            if response.status_code == 201:
                self._print_success(response.json()['msg'])
                return True
            else:
                self._print_error(response.json()['msg'])
                return False
        except requests.ConnectionError:
            self._print_error("Nem sikerült kapcsolódni a szerverhez.")
            return False

    def login(self, username, password):
        try:
            response = requests.post(f"{self.base_url}/login", json={"username": username, "password": password})
            if response.status_code == 200:
                data = response.json()
                self.token = data['access_token']
                self.username = data['username']
                self._print_success(f"Bejelentkezve mint '{self.username}'.")
                return True
            else:
                self._print_error(response.json()['msg'])
                return False
        except requests.ConnectionError:
            self._print_error("Nem sikerült kapcsolódni a szerverhez.")
            return False

    def list_rooms(self):
        try:
            response = requests.get(f"{self.base_url}/rooms", headers=self._get_auth_headers())
            if response.status_code == 200:
                rooms = response.json()
                if not rooms:
                    self._print_info("Nincsenek szobáid. Hozz létre egyet vagy fogadj el egy meghívót.")
                    return rooms
                print(f"{bcolors.HEADER}--- Saját szobák ---{bcolors.ENDC}")
                for room in rooms:
                    print(f"  ID: {room['id']}, Név: {room['name']}")
                return rooms
            else:
                self._print_error(f"Szobák lekérdezése sikertelen ({response.status_code}): {response.text}")
                return None
        except requests.ConnectionError:
            self._print_error("Nem sikerült kapcsolódni a szerverhez.")
            return None

    def create_room(self, name):
        try:
            response = requests.post(f"{self.base_url}/rooms/create", headers=self._get_auth_headers(), json={"name": name})
            if response.status_code == 201:
                self._print_success(f"'{name}' szoba létrehozva.")
                return response.json()
            else:
                self._print_error(f"Szoba létrehozása sikertelen: {response.json()['msg']}")
                return None
        except requests.ConnectionError:
            self._print_error("Nem sikerült kapcsolódni a szerverhez.")
            return None

    def send_message(self, text=None, image_path=None):
        if not self.current_room_id: return
        if not text and not image_path:
            self._print_error("Nincs mit küldeni.")
            return

        url = f"{self.base_url}/rooms/{self.current_room_id}/send"
        data, files = {}, {}
        if text: data['message'] = text
        if image_path:
            if not os.path.exists(image_path):
                self._print_error(f"A fájl nem található: {image_path}"); return
            try:
                files['image'] = open(image_path, 'rb')
            except IOError as e:
                self._print_error(f"Hiba a fájl megnyitásakor: {e}"); return
        try:
            response = requests.post(url, headers=self._get_auth_headers(), data=data, files=files)
            if response.status_code != 201:
                self._print_error(f"Üzenetküldés sikertelen: {response.text}")
        except requests.ConnectionError: self._print_error("Nem sikerült kapcsolódni a szerverhez.")
        finally:
            if 'image' in files: files['image'].close()

    def invite_user(self, username_to_invite):
        if not self.current_room_id: return
        url = f"{self.base_url}/rooms/{self.current_room_id}/invite"
        try:
            response = requests.post(url, headers=self._get_auth_headers(), json={'username': username_to_invite})
            if response.status_code == 200: self._print_success(response.json()['msg'])
            else: self._print_error(response.json()['msg'])
        except requests.ConnectionError: self._print_error("Nem sikerült kapcsolódni a szerverhez.")
    
    def list_invitations(self):
        try:
            url = f"{self.base_url}/invitations" # JAVÍTVA: Helyes URL
            response = requests.get(url, headers=self._get_auth_headers())
            if response.status_code == 200:
                invites = response.json()
                if not invites:
                    self._print_info("Nincsenek függőben lévő meghívóid.")
                    return None
                print(f"{bcolors.HEADER}--- Függőben lévő meghívók ---{bcolors.ENDC}")
                for invite in invites:
                    print(f"  ID: {bcolors.BOLD}{invite['id']}{bcolors.ENDC}, Szoba: '{invite['room_name']}', Meghívott: {invite['inviter']}")
                return invites
            else:
                self._print_error(f"Meghívók lekérdezése sikertelen ({response.status_code}): {response.text}")
                return None
        except requests.ConnectionError:
            self._print_error("Nem sikerült kapcsolódni a szerverhez.")
            return None

    def process_invitation(self, invite_id, action):
        if action not in ['accept', 'decline']: return
        url = f"{self.base_url}/invitations/{invite_id}/{action}" # JAVÍTVA: Helyes URL
        try:
            response = requests.post(url, headers=self._get_auth_headers())
            if response.status_code == 200: self._print_success(response.json()['msg'])
            else: self._print_error(response.json()['msg'])
        except requests.ConnectionError: self._print_error("Nem sikerült kapcsolódni a szerverhez.")

    def _poll_for_messages(self):
        while self.polling_active:
            try:
                params = {'since_id': self.last_message_id}
                url = f"{self.base_url}/rooms/{self.current_room_id}/messages"
                response = requests.get(url, headers=self._get_auth_headers(), params=params, timeout=30)
                
                if response.status_code == 200:
                    messages = response.json()
                    if messages:
                        sys.stdout.write(f"\r{' ' * (len(self.username) + 2)}\r") # Prompt törlése
                        for msg in messages:
                            sender_color = bcolors.OKBLUE if msg['sender'] != self.username else bcolors.OKGREEN
                            print(f"{sender_color}{msg['sender']}{bcolors.ENDC} ({msg['timestamp']}): ", end="")
                            if msg['message']: print(f"{msg['message']}")
                            if msg['image_url']: print(f"  {bcolors.WARNING}[KÉP] {msg['image_url']}{bcolors.ENDC}")
                            self.last_message_id = msg['id']
                        sys.stdout.write(f"{self.username}> "); sys.stdout.flush()
            except (requests.ConnectionError, requests.Timeout):
                time.sleep(5)
            except Exception:
                pass
            time.sleep(3)
    
    def start_chatting(self):
        self.polling_active = True
        self.last_message_id = 0
        self._print_info("Csatlakoztál a szobához. Gépelj üzenetet, vagy a '/help' paranccsal kérj segítséget.")
        polling_thread = threading.Thread(target=self._poll_for_messages, daemon=True)
        polling_thread.start()
        while True:
            try:
                sys.stdout.write(f"{self.username}> "); sys.stdout.flush()
                message = input()
                if message.startswith('/'):
                    parts = message.split(' ', 1)
                    command = parts[0].lower()
                    if command == '/exit':
                        self.polling_active = False
                        self._print_info("Kilépés a szobából...")
                        break
                    elif command == '/help':
                        print(f"{bcolors.HEADER}--- Parancsok ---{bcolors.ENDC}\n /image <útvonal> | /invite <felhasználó> | /exit | /quit")
                    elif command == '/image' and len(parts) > 1: self.send_message(image_path=parts[1])
                    elif command == '/invite' and len(parts) > 1: self.invite_user(parts[1])
                    elif command == '/quit':
                        self.polling_active = False
                        sys.exit(f"{bcolors.OKCYAN}Viszlát!{bcolors.ENDC}")
                    else:
                        self._print_error("Ismeretlen vagy hiányos parancs. Próbáld: /help")
                elif message:
                    self.send_message(text=message)
            except (KeyboardInterrupt, EOFError):
                self.polling_active = False
                print(f"\n{bcolors.OKCYAN}Viszlát!{bcolors.ENDC}")
                break
        if polling_thread.is_alive():
            polling_thread.join(timeout=1)

def main():
    client = ChatClient(SERVER_URL)
    print(f"{bcolors.BOLD}Üdv a Parancssori Chatben!{bcolors.ENDC}")
    while not client.token:
        action = input("Szeretnél [l]ogin vagy [r]egister? ").lower()
        if action in ['r', 'register']:
            client.register(input("Felhasználónév: "), getpass("Jelszó: "))
        elif action in ['l', 'login']:
            client.login(input("Felhasználónév: "), getpass("Jelszó: "))
        else:
            print("Érvénytelen választás.")

    while True:
        print("\n" + "-"*20)
        action = input(f"Válassz opciót: [l]istázd a szobákat | [i]nvites | [c]reate | [q]uit\nVálasztás: ").lower()
        print("-"*20)
        if action in ['q', 'quit']: break
        elif action in ['c', 'create']:
            room_name = input("Új szoba neve: ")
            if room_name.strip(): client.create_room(room_name.strip())
        elif action in ['i', 'invites']:
            invites = client.list_invitations()
            if invites:
                try:
                    invite_id_str = input("Add meg az elfogadni/elutasítani kívánt meghívó ID-jét (vagy enter a visszalépéshez): ")
                    if not invite_id_str: continue
                    invite_id = int(invite_id_str)
                    if any(i['id'] == invite_id for i in invites):
                        sub_action = input(f"Szeretnéd [a]ccept vagy [d]ecline a(z) {invite_id} ID-jú meghívót? ").lower()
                        if sub_action in ['a', 'accept']: client.process_invitation(invite_id, 'accept')
                        elif sub_action in ['d', 'decline']: client.process_invitation(invite_id, 'decline')
                    else: client._print_error("Nincs ilyen ID-jú meghívód.")
                except (ValueError, TypeError): client._print_error("Érvénytelen ID.")
        elif action in ['l']:
            rooms = client.list_rooms()
            if rooms:
                try:
                    room_id_str = input("Add meg a szoba ID-jét a belépéshez (vagy enter a visszalépéshez): ")
                    if not room_id_str: continue
                    room_id = int(room_id_str)
                    if any(r['id'] == room_id for r in rooms):
                        client.current_room_id = room_id
                        client.start_chatting()
                    else: client._print_error("Nincs ilyen ID-jú szobád.")
                except (ValueError, TypeError): client._print_error("Érvénytelen ID.")
        else: client._print_error("Ismeretlen parancs.")

    print(f"{bcolors.OKCYAN}Viszlát!{bcolors.ENDC}")

if __name__ == '__main__':
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        print(f"\n{bcolors.OKCYAN}Viszlát!{bcolors.ENDC}")