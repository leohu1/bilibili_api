import asyncio
import os

from textual import on
from textual.app import App, ComposeResult
from textual.events import Mount
from textual.screen import Screen, ModalScreen
from textual.validation import ValidationResult, Validator
from textual.widgets import Header, Input, Label, ListItem, ListView, Pretty, Button
from textual.containers import Grid

from bilibili_api import ResponseCodeException, video
from bilibili_api.video import VideoDownloadURLDataDetecter, AudioStreamDownloadURL, VideoStreamDownloadURL, AudioQuality
import logging
import aria2p



class EditScreen(ModalScreen):
    """Screen with a dialog to Edit."""

    def __init__(self, bvid, name: str | None = None, id: str | None = None, classes: str | None = None) -> None:
        super().__init__(name, id, classes)
        self.bvid = bvid

    def compose(self) -> ComposeResult:
        yield Grid(
            Label("What to do?", id="question"),
            Button("Delete", variant="error", id="delete"),
            Button("Cancel", variant="primary", id="cancel"),
            id="dialog",
        )

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "delete":
            
        else:
            self.app.pop_screen()


class VideoDetailScreen(Screen):
    info = []
    v_info = {}
    v = None
    def __init__(self, bvid, name: str | None = None, id: str | None = None, classes: str | None = None) -> None:
        super().__init__(name, id, classes)
        self.bvid = bvid
        assert self.app.path is not None
        asyncio.create_task(self.GetData())
    
    async def GetData(self):
        for _ in range(5):
            try:
                self.v = video.Video(bvid=self.bvid)
                self.v_info = await self.v.get_info()
                self.query_one(Label).update(f"BVID: {self.bvid} - {self.v_info['title']}")
                # 获取信息
                self.info = await self.v.get_pages()
                lise_view = self.query_one(ListView)
                for page in self.info:
                    logging.debug(f"Processing page: {page}")
                    filename = f"{self.bvid}_{page['page']}.mp3"
                    if os.path.exists(os.path.join(self.app.path, filename)):
                        status = "[已下载]"
                    else:
                        status = "[未下载]"
                    lise_view.append(ListItem(Button(f"{page['page']} - {page['part']} {status}")))
            except TimeoutError:
                await asyncio.sleep(1)
                continue
            except ResponseCodeException as e:
                self.query_one(ListView).append(
                    ListItem(Label(f"{self.bvid} - ResponseCodeException: {e.code}"))
                    )
                break
            except Exception as e:
                self.query_one(ListView).append(ListItem(Label(f"{self.bvid} - {e}")))
                break
            break

    @on(Button.Pressed)
    async def on_button_pressed(self, event: Button.Pressed) -> None:
        aria2 = aria2p.API(
            aria2p.Client(
                host="http://localhost",
                port=6800,
                secret="YNnJNPyt2YhdEGpDZCPe"
            )
        )
        assert isinstance(self.v, video.Video)
        id = str(event.button.label).split(" - ")[0]
        data = await self.v.get_download_url(int(id))
        dd = VideoDownloadURLDataDetecter(data)
        # print(dd.check_video_and_audio_stream())
        best_streams = dd.detect_best_streams()
        for stream in best_streams:
            # print(stream)
            if isinstance(stream, AudioStreamDownloadURL):
                aria2.add(stream.url, options={
                    "dir": os.path.abspath(self.app.path), 
                    "out": f"{self.bvid}_{id}.mp4",
                    "header": "User-Agent: Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36 Edg/140.0.0.0",
                    "max-concurrent-downloads": 1,
                    "max-connection-per-server": 5
                    })

    def compose(self) -> ComposeResult:
        yield Header()
        yield Label(f"BVID: {self.bvid}")
        yield ListView(id="list_view")


class BiliMp3GetApp(App):
    TITLE = "Bilibili MP3 Get"
    path=None
    loading=False
    def compose(self) -> ComposeResult:
        yield Header()
        yield Input(
            placeholder="Path", 
            id="path_input",
            validators=[PathValidator()]
        )
        # yield Button("Start", id="start_button")
        yield Pretty([])
        yield ListView(id="list_view")

    @on(Input.Submitted)
    async def on_input(self, event: Input.Submitted) -> None:
        # 获取输入的路径
        if not event.validation_result.is_valid:  
            self.query_one(Pretty).update(event.validation_result.failure_descriptions)
        else:
            if self.loading:
                return
            self.loading=True
            self.query_one(Pretty).update([])
            self.path = event.value
            files: dict[str, list] = {}
            tasks = []
            for i in os.listdir(event.value):
                if i.startswith("BV"):
                    bvid = i.split(".")[0].split("_")[0]
                    if bvid not in files:
                        files[bvid] = []
                    files[bvid].append(i)
            # await asyncio.sleep(1)
            for i in files:
        # print(i)
                tasks.append(asyncio.create_task(self.getTitle(i)))
            await asyncio.gather(*tasks)
            self.loading=False

    @on(Button.Pressed)
    async def on_button_pressed(self, event: Button.Pressed) -> None:
        logging.debug(f"Button pressed: {event.button.label}")
        bvid = str(event.button.label).split(" - ")[0]
        await self.push_screen(VideoDetailScreen(bvid))

    async def getTitle(self, bvid) -> None:
        for _ in range(5):
            try:
                v = video.Video(bvid=bvid)
                # 获取信息
                info = await v.get_info()
                self.query_one(ListView).append(ListItem(Button(f"{bvid} - {info["title"]}")))
            except TimeoutError:
                await asyncio.sleep(1)
                continue
            except ResponseCodeException as e:
                self.query_one(ListView).append(
                    ListItem(Label(f"{bvid} - ResponseCodeException: {e.code}"))
                    )
                break
            except Exception as e:
                self.query_one(ListView).append(ListItem(Label(f"{bvid} - {e}")))
                break
            break


class PathValidator(Validator):  
    def validate(self, value: str) -> ValidationResult:
        """Check a string is equal to its reverse."""
        if os.path.exists(value):
            return self.success()
        else:
            return self.failure(f"{value} is not a valid path")


if __name__ == "__main__":
    logging.basicConfig(filename='app.log', level=logging.DEBUG)
    app = BiliMp3GetApp()
    app.run()


# async def main():
    
            
            

# if __name__ == "__main__":
#     asyncio.run(main())
