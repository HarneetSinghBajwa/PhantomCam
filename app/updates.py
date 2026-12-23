"""Read public release metadata only. No executable download or automatic install."""
import json
import time
from email.utils import parsedate_to_datetime

from PySide6.QtCore import QObject, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkRequest, QNetworkReply

from . import BUILD, REPO
from .versioning import version

RELEASES = f"https://github.com/{REPO}/releases"
API = f"https://api.github.com/repos/{REPO}/releases?per_page=50"
MAX_BYTES = 1024*1024
MARKER = "Available for Windows 11 x64"


def select_release(entries, current=BUILD):
    best=version(current)
    found=None
    if not best or not isinstance(entries,list):
        return None
    for entry in entries:
        if not isinstance(entry,dict) or entry.get("draft") is not False:
            continue
        tag,body=entry.get("tag_name"),entry.get("body")
        if not isinstance(tag,str) or not tag.startswith("v") or not isinstance(body,str):
            continue
        key=version(tag[1:])
        if not key or key<=best or entry.get("prerelease") is not (not key[3]):
            continue
        if version(current)[3] and not key[3]:
            continue
        lines=body.splitlines()
        if not lines or lines[0].strip()!=MARKER:
            continue
        filename=f"PhantomCam-{tag[1:]}-Setup-x64.exe"
        assets=entry.get("assets")
        if not isinstance(assets,list) or not any(isinstance(a,dict) and a.get("name")==filename
                and a.get("state")=="uploaded" and a.get("browser_download_url")==f"{RELEASES}/download/{tag}/{filename}"
                for a in assets):
            continue
        note=next((x.strip() for x in lines[1:] if x.strip()),"See the release notes on GitHub.")
        found=(tag,"".join(c for c in note if c.isprintable())[:140])
        best=key
    return found


class Updates(QObject):
    result=Signal(str,str,bool)

    def __init__(self,owner):
        super().__init__(owner)
        self.owner=owner
        self.net=QNetworkAccessManager(self)
        self.pending=None
        self.offer=None
        self.cooldown=0
        self.later=None
        self.opening=None

    def check(self,manual=False):
        data=self.owner.data
        now=time.time()
        last=data.get("last_check",0)
        if not manual and (not data.get("updates",True) or
                (isinstance(last,(int,float)) and 0<=now-last<86400)):
            return
        if self.pending is not None or self.cooldown>now:
            if manual:
                self.result.emit("","Check pending or rate limited. Try again later.",True)
            return
        if not manual:
            data["last_check"]=int(now)
            self.owner.cache()
        request=QNetworkRequest(QUrl(API))
        request.setRawHeader(b"Accept", b"application/vnd.github+json")
        request.setRawHeader(b"User-Agent", b"PhantomCam-Windows")
        attr=QNetworkRequest.Attribute
        request.setAttribute(attr.RedirectPolicyAttribute,QNetworkRequest.RedirectPolicy.ManualRedirectPolicy)
        for option in (attr.CookieLoadControlAttribute,attr.CookieSaveControlAttribute):
            request.setAttribute(option,QNetworkRequest.LoadControl.Manual)
        request.setTransferTimeout(6000)
        reply=self.net.get(request)
        self.pending=reply
        reply.finished.connect(lambda:self.finish(reply,manual))
        reply.readyRead.connect(lambda:reply.abort() if reply.bytesAvailable()>MAX_BYTES else None)
        QTimer.singleShot(10000,reply,reply.abort)

    def finish(self,reply,manual):
        self.pending=None
        requested,self.opening=self.opening,None
        try:
            if (reply.error()!=QNetworkReply.NetworkError.NoError or reply.bytesAvailable()>MAX_BYTES or
                    reply.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute)!=200):
                retry=bytes(reply.rawHeader("Retry-After")).decode("ascii","ignore")
                reset=bytes(reply.rawHeader("X-RateLimit-Reset")).decode("ascii","ignore")
                now=time.time()
                self.cooldown=now+60
                if reset.isdecimal() and bytes(reply.rawHeader("X-RateLimit-Remaining"))==b"0":
                    self.cooldown=max(self.cooldown,int(reset))
                if retry:
                    try:
                        until=now+int(retry) if retry.isdecimal() else parsedate_to_datetime(retry).timestamp()
                        self.cooldown=max(until,self.cooldown)
                    except (TypeError, ValueError, OverflowError):
                        pass
                raise ValueError
            payload=json.loads(bytes(reply.readAll()))
            if not isinstance(payload,list):
                raise ValueError
            self.offer=select_release(payload)
            self.owner.data["last_check"]=int(time.time())
            self.owner.cache()
            if requested and self.offer and requested==self.offer[0] and self.owner.can_notify():
                QDesktopServices.openUrl(QUrl(f"{RELEASES}/tag/{requested}"))
            elif self.offer and (manual or self.offer[0]!=self.later):
                self.result.emit(*self.offer,manual)
            elif not self.offer and manual:
                self.result.emit("","No newer compatible release found.",True)
        except (ValueError,TypeError,RecursionError):
            if manual:
                self.result.emit("","Update check unavailable. Try again later.",True)
        finally:
            reply.deleteLater()

    def review(self):
        if not self.offer or self.pending is not None or not self.owner.can_notify():
            return
        if self.cooldown<=time.time():
            self.opening=self.offer[0]
        self.check(True)
