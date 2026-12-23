"""A small declarative drawing vocabulary. No SVG, files, URLs, generated code or commands."""
from pydantic import BaseModel,Field,model_validator
from typing import Literal
ART="""
默认从消费者问题到整体收益，单功能只是证据。把多个可见变化连成故事，尊重 separate 的边界。优先运用仓库产品截图，用焦点描述观众应注意的区域。界面没有展示的动作不能声称实拍。设计一件贯穿故事的可辨认物品，源自本产品所处理的真实事物或数据。自己绘制扁平商业插画，简洁、清晰的轮廓，避免无意义的方框。另输出 symbol 对象，不能遗漏。
symbol 格式 {"subject":"主要视觉物品名","layers":[["ellipse",50,50,84,84,"#FAC047"]]}。100×100透明画布，按从后到前顺序给出6–16个绘制指令。每个数组六项。形状 rect、round、ellipse 用 [形状,中心x,中心y,宽,高,"#RRGGBB"]，line 用 ["line",起点x,起点y,终点x,终点y,"#RRGGBB"]。所有数值为0–100。用鲜明的形状和细节让物品无需文字也能辨认。主物体占画布80%左右。禁止绘制虚构控件、平台商标或未获证实的结果。"""
class Symbol(BaseModel):
    subject:str=Field(min_length=1,max_length=64)
    layers:list[tuple[Literal['rect','round','ellipse','line'],float,float,float,float,str]]=Field(min_length=2,max_length=24)
    @model_validator(mode='after')
    def check(self):
        import re,math
        for layer in self.layers:
            if not re.fullmatch('#[0-9a-fA-F]{6}',layer[-1]):raise ValueError('invalid pigment')
            if any(not math.isfinite(n) or not 0<=n<=100 for n in layer[1:5]):raise ValueError('invalid coordinate')
        return self

