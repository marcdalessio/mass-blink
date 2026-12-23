#!/usr/bin/env python3
"""Procedurally generate original, labelled raster triples for a visual edit gate.

Labels and regions describe deliberate edits. No gate implementation or scores are
used by the generator. Both sets are deterministic but use distinct layouts.
"""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
import random

import numpy as np
from PIL import Image, ImageColor, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
FONT_DIR = Path('/System/Library/Fonts/Supplemental')
FONTS = {'regular': 'Arial.ttf', 'bold': 'Arial Bold.ttf', 'serif': 'Georgia.ttf',
         'serifbold': 'Georgia Bold.ttf', 'condensed': 'DIN Condensed Bold.ttf'}
RESAMPLE = Image.Resampling.LANCZOS


class Canvas:
    def __init__(self, size, background):
        self.size = size
        self.s = 2
        self.sx = size[0] / 800
        self.sy = size[1] / 500
        self.im = Image.new('RGB', (size[0] * self.s, size[1] * self.s), background)
        self.d = ImageDraw.Draw(self.im)

    def px(self, point):
        x, y = point
        return round(x * self.sx), round(y * self.sy)

    def bp(self, point):
        x, y = self.px(point)
        return x * self.s, y * self.s

    def box(self, bounds):
        return (*self.px(bounds[:2]), *self.px(bounds[2:]))

    def bbox(self, bounds):
        return tuple(v * self.s for v in self.box(bounds))

    def rect(self, bounds, fill, radius=0, outline=None, width=1):
        if radius:
            self.d.rounded_rectangle(self.bbox(bounds), radius=max(1, round(radius * self.s * self.sx)), fill=fill,
                                     outline=outline, width=max(1, round(width * self.s * self.sx)))
        else:
            self.d.rectangle(self.bbox(bounds), fill=fill, outline=outline, width=max(1, round(width * self.s * self.sx)))

    def ellipse(self, bounds, fill, outline=None, width=1):
        self.d.ellipse(self.bbox(bounds), fill=fill, outline=outline, width=max(1, round(width * self.s * self.sx)))

    def line(self, points, fill, width=1):
        self.d.line([self.bp(p) for p in points], fill=fill, width=max(1, round(width * self.s * self.sx)), joint='curve')

    def poly(self, points, fill):
        self.d.polygon([self.bp(p) for p in points], fill=fill)

    def text(self, pos, value, size=17, fill='#252b30', style='regular', anchor=None):
        font = ImageFont.truetype(str(FONT_DIR / FONTS[style]), max(10, round(size * self.s * min(self.sx, self.sy))))
        self.d.text(self.bp(pos), value, font=font, fill=fill, anchor=anchor)

    def finish(self):
        return self.im.resize(self.size, RESAMPLE)

    def spec(self, broad, inner, outside, move_region, move_feature, move_bg, remove, remove_bg, tiny):
        return {
            'broad': self.box(broad), 'inner': self.px(inner), 'outside': self.px(outside),
            'move_region': self.box(move_region), 'move_feature': self.box(move_feature), 'move_bg': move_bg,
            'remove': self.box(remove), 'remove_bg': remove_bg, 'tiny': self.px(tiny),
        }


def dev_weather(size, i):
    c = Canvas(size, '#ecf1f3')
    c.rect((26,22,774,478), '#ffffff', 18)
    c.text((55,47), 'FIELD / WEATHER', 14, '#52717f', 'bold')
    c.text((55,76), 'Harbour forecast', 32, '#152e3b', 'bold')
    c.text((55,114), 'Tuesday  •  Coast station 14', 14, '#697980')
    c.rect((54,150,440,340), '#d9e8ed', 14)
    c.ellipse((82,185,158,261), '#f3bb64')
    c.ellipse((114,215,173,263), '#f9faf7')
    c.ellipse((138,205,186,263), '#f9faf7')
    c.rect((110,241,199,263), '#f9faf7', 11)
    c.text((225,183), f'{16+i%5}°', 70, '#274d5e', 'bold')
    c.text((227,264), 'Partly cloudy', 17, '#365768')
    c.text((227,294), 'Feels like 15°', 13, '#597887')
    for k,(label,value) in enumerate([('Wind','18 km/h'),('Visibility','12 km'),('Humidity','68%')]):
        y = 156+k*62
        c.rect((461,y,741,y+51),'#f4f6f6',8)
        c.text((476,y+10),label,13,'#68797e'); c.text((727,y+12),value,16,'#193b4a','bold','ra')
    c.text((58,365),'OUTLOOK',14,'#5d7984','bold')
    for k,(day,temp) in enumerate([('Wed','17°'),('Thu','18°'),('Fri','15°'),('Sat','20°'),('Sun','19°')]):
        x=59+k*137
        c.text((x,404),day,17); c.text((x,435),temp,19,'#274d5e','bold')
    c.ellipse((699,68,719,88),'#6baf99')
    c.text((695,105), 'Live', 12, '#557b70')
    return c.finish(),c.spec((53,149,442,342),(210,316),(680,383),(673,52,747,97),(696,65,722,91),'#ffffff',(695,66,723,91),'#ffffff',(408,108))


def dev_ticket(size,i):
    c=Canvas(size,'#f4efe6')
    c.rect((51,64,749,431),'#fdfbf4',16)
    c.rect((51,64,749,139),'#233b3d',16)
    c.rect((51,111,749,139),'#233b3d')
    c.text((73,77),'L I N E   S E V E N',24,'#fcf7e9','bold')
    c.text((713,97),'BOARDING PASS',14,'#dde4d9','regular','rm')
    c.text((73,170),'MOSS POINT',18,'#8e7563','bold'); c.text((73,199),'A18',57,'#263b3b','condensed')
    c.text((350,170),'RED HARBOR',18,'#8e7563','bold'); c.text((350,199),'B07',57,'#263b3b','condensed')
    c.line([(242,232),(305,232)],'#b7805b',3); c.poly([(310,232),(295,223),(295,241)],'#b7805b')
    for x,label,value in [(73,'Departure','09:40'),(254,'Gate','04'),(388,'Seat',f'{8+i%6}C')]:
        c.text((x,305),label,14,'#8e7563'); c.text((x,329),value,25,'#263b3b','bold')
    for y in range(151,420,17): c.line([(546,y),(546,y+9)],'#d9cdb9',2)
    for k in range(30):
        x=571+k*5
        if (k*7+3)%11>3: c.rect((x,278,x+2+(k%2),379),'#263b3b')
    c.text((571,395),'MSP • 0804',13,'#586664')
    c.ellipse((591,169,629,207),'#d0a079')
    c.line([(600,188),(609,196),(622,179)],'#fff9e8',3)
    return c.finish(),c.spec((68,166,520,279),(328,253),(531,397),(568,151,675,222),(586,164,634,212),'#fdfbf4',(586,164,634,212),'#fdfbf4',(502,375))


def dev_sunrise(size,i):
    c=Canvas(size,'#f1dcc7')
    c.rect((34,31,766,469),'#f8e9d8',1)
    c.rect((49,46,751,454),'#e6bb9d')
    c.ellipse((309,74,518,283),'#f7dfa3')
    c.poly([(49,250),(185,158),(287,238),(419,154),(543,235),(649,157),(751,206),(751,454),(49,454)],'#b47d78')
    c.poly([(49,326),(175,250),(291,299),(395,235),(522,306),(623,243),(751,310),(751,454),(49,454)],'#5d7470')
    c.poly([(49,384),(198,329),(339,381),(489,316),(670,380),(751,345),(751,454),(49,454)],'#455f5b')
    for n in range(4): c.line([(407+n*13,381+n*12),(517-n*7,381+n*12)],'#b9aa89',2)
    c.line([(115,111),(122,104),(130,111),(139,103),(147,110)],'#775f61',3)
    c.line([(165,115),(172,108),(180,115),(189,107),(196,114)],'#775f61',2)
    c.text((68,424),f'RIDGE 0{1+i%9}',14,'#f7dfa3','bold')
    return c.finish(),c.spec((49,244,751,399),(542,280),(681,72),(92,81,157,137),(110,99,151,116),'#e6bb9d',(161,103,200,119),'#e6bb9d',(228,100))


def dev_audio(size,i):
    c=Canvas(size,'#232a37')
    c.rect((42,33,758,467),'#313b49',20)
    c.rect((60,51,394,449),'#171f29',13)
    c.rect((82,76,372,366),'#dbc391',12)
    for j,col in enumerate(['#c48f6d','#755d70','#465f71','#284e56']):
        x=105+j*31; y=107+j*25
        c.ellipse((x,y,352-j*21,347-j*12),None,col,8)
    c.text((102,398),'Northern Studies',22,'#f8ebd3','bold')
    c.text((103,428),'Nola Wright',13,'#96a4ad')
    c.text((418,76),'Up next',27,'#f4e5cf','bold')
    for k,track in enumerate(['Pine light','Sketch no. 4','Offshore','Clouded glass','Slow return']):
        y=131+k*54
        c.rect((415,y,735,y+44),'#3c4755',6)
        c.text((429,y+13),track,17,'#e1e6e9'); c.text((716,y+14),f'{k+2}:{15+i%3*9+k:02}',13,'#a4b1b8','regular','ra')
    c.rect((419,414,725,422),'#596673',4); c.rect((419,414,526,422),'#e0b584',4)
    c.ellipse((525,408,543,426),'#f4dfb9')
    c.ellipse((696,73,712,89),'#9ab59e')
    return c.finish(),c.spec((80,75,373,367),(300,294),(714,378),(671,61,742,103),(692,69,716,93),'#313b49',(692,69,716,93),'#313b49',(469,395))


def shop(size,i):
    c=Canvas(size,'#f7f5ec')
    c.text((37,28),'PLOT & STEM',23,'#243f35','serifbold'); c.text((390,38),'Plants       Supplies       Field notes',15,'#596c57')
    c.line([(37,70),(763,70)],'#d9dacf',1)
    c.rect((36,91,399,455),'#dce4d5',12)
    c.ellipse((79,430,354,454),'#bbc6b2')
    c.poly([(174,305),(277,305),(265,438),(186,438)],'#b47559'); c.rect((167,293,284,316),'#cf8967',6)
    for p,q,col in [((226,298),(139,156),'#4a7b53'),((228,299),(292,123),'#739c66'),((227,305),(242,105),'#5f8c5c'),((226,307),(333,196),'#396c4f'),((221,304),(116,228),'#91a879')]:
        c.line([p,q], '#3f6744',5); x,y=q; c.ellipse((x-42,y-20,x+36,y+27),col)
    c.text((425,99),'HOUSEPLANT / 07',13,'#7a8b67','bold')
    c.text((425,137),'The Alder fern',37,'#263b31','serifbold')
    c.text((425,191),'Soft foliage for a bright corner.',16,'#526351')
    c.text((425,224),f'${38+i%5}.00',26,'#263b31','bold')
    c.rect((424,273,763,325),'#294e3d',7); c.text((594,299),'Add to basket',17,'#f5f2e6','bold','mm')
    c.text((429,348),'Care level',15,'#526351'); c.text((429,377),'Water every 7–10 days',15,'#526351')
    c.text((429,405),'Indirect sunlight',15,'#526351')
    c.ellipse((727,102,743,118),'#9ab27e')
    return c.finish(),c.spec((37,92,400,455),(110,351),(745,432),(706,85,759,131),(723,98,747,122),'#f7f5ec',(723,98,747,122),'#f7f5ec',(669,244))


def ledger(size,i):
    c=Canvas(size,'#eef2f8')
    c.rect((0,0,168,500),'#1f3154'); c.text((21,35),'BRIDGE',24,'#e9f1fb','bold')
    for k,s in enumerate(['Overview','Accounts','Activity','Cards','Settings']):
        y=105+k*52
        if k==1:c.rect((13,y-8,157,y+27),'#344d75',6)
        c.text((28,y),s,17,'#edf3fc' if k==1 else '#a7b7cc')
    c.text((194,31),'Cash accounts',29,'#253451','bold')
    c.text((194,68),'Monday, 14 April',14,'#6b7891')
    c.rect((190,103,777,260),'#ffffff',12)
    c.text((210,124),'Available balance',16,'#6b7891'); c.text((210,150),f'${6+i%3},483.10',39,'#233c66','bold')
    c.text((211,208),'+ 3.2% this month',15,'#31856d','bold')
    pts=[(498,215),(531,202),(555,207),(591,170),(628,180),(672,148),(729,155),(754,133)]
    c.poly([*pts,(754,232),(498,232)],'#dae9f3'); c.line(pts,'#4677ad',3)
    c.rect((190,280,777,474),'#ffffff',12); c.text((210,297),'Recent activity',19,'#253451','bold')
    for k,(name,amount) in enumerate([('The Corner Studio','− $84.20'),('Client payment','+ $460.00'),('Green route','− $21.35')]):
        y=334+k*43;c.ellipse((211,y,236,y+25),'#e7edf5'); c.text((223,y+12),name[0],13,'#516b90','bold','mm')
        c.text((250,y+4),name,15,'#314361'); c.text((750,y+4),amount,15,'#314361','bold','ra')
        if k<2:c.line([(247,y+35),(750,y+35)],'#edf0f3',1)
    c.rect((724,35,750,51),'#78b3cf',5)
    return c.finish(),c.spec((192,104,775,259),(482,238),(710,451),(703,24,767,67),(720,31,754,55),'#eef2f8',(720,31,754,55),'#eef2f8',(412,82))


def calendar(size,i):
    c=Canvas(size,'#faf9f7')
    c.text((30,24),'Juniper',25,'#645a80','serifbold'); c.text((185,30),'Schedule',20,'#514866','bold')
    c.text((31,84),'May / Week 3',30,'#302b39','bold')
    c.rect((644,83,771,119),'#705f91',7); c.text((708,101),'New event',14,'#ffffff','bold','mm')
    labels=['Mon 13','Tue 14','Wed 15','Thu 16','Fri 17']
    for k,label in enumerate(labels):
        x=94+k*136;c.text((x+67,147),label,15,'#655d70','bold','mm')
        c.line([(x,163),(x,467)],'#e5e0e6',1)
    for k in range(6):
        y=174+k*57;c.text((36,y+5),f'{9+k}:00',13,'#8b8290')
        c.line([(94,y),(774,y)],'#e5e0e6',1)
    for col,top,height,label,detail,color in [(0,180,77,'Studio','A. Reyes','#e8dbef'),(1,249,51,'Planning','Room 2','#f6e1d6'),(2,189,113,'Workshop','Team B','#e0e7f4'),(3,357,95,'Design review','Online','#daf0df'),(4,236,64,'Check-in','15 mins','#f7e5d6')]:
        x=101+col*136;c.rect((x,top,x+121,top+height),color,6); c.text((x+8,top+9),label,13,'#443e51','bold'); c.text((x+8,top+29),detail,12,'#665d70')
    c.ellipse((726,26,742,42),'#bca9ce')
    return c.finish(),c.spec((99,177,499,307),(366,291),(756,449),(701,14,761,61),(722,22,746,46),'#faf9f7',(722,22,746,46),'#faf9f7',(610,140))


def transit(size,i):
    c=Canvas(size,'#f3f5ef')
    c.rect((25,18,775,482),'#ffffff',15)
    c.text((50,39),'COVE TRANSIT',16,'#486f6e','bold'); c.text((49,71),'Your afternoon route',31,'#263f41','bold')
    c.rect((49,118,751,239),'#dfece7',12)
    for x,y,rad in [(77,139,8),(290,175,8),(500,167,8),(708,207,8)]: c.ellipse((x-rad,y-rad,x+rad,y+rad),'#fbfcf9','#81a69b',2)
    c.line([(77,139),(192,139),(290,175),(398,175),(500,167),(599,207),(708,207)],'#288572',4)
    c.text((70,185),'Market',14,'#3b625a','bold'); c.text((633,154),'Old Quay',14,'#3b625a','bold')
    c.text((57,266),'Fastest / 28 min',24,'#263f41','bold'); c.text((57,298),'Leaves at 14:2'+str(i%9),15,'#829492')
    c.line([(80,345),(80,440)],'#288572',3); c.ellipse((70,336,90,356),'#ffffff','#288572',3); c.ellipse((70,431,90,451),'#ffffff','#288572',3)
    c.rect((106,331,180,361),'#288572',7); c.text((143,346),'T4',14,'#ffffff','bold','mm')
    c.text((195,336),'Market Square',20,'#263f41','bold'); c.text((195,362),'12 min  •  5 stops',13,'#829492')
    c.text((107,427),'Old Quay',20,'#263f41','bold'); c.text((727,431),'14:50',18,'#263f41','bold','ra')
    c.ellipse((706,54,724,72),'#efa964')
    return c.finish(),c.spec((49,118,751,239),(456,213),(656,280),(683,40,746,85),(702,50,728,76),'#ffffff',(702,50,728,76),'#ffffff',(668,385))


def museum(size,i):
    c=Canvas(size,'#ede6d9')
    c.rect((116,22,682,478),'#f5f0e2')
    c.text((143,43),'K M A',18,'#625f50','bold'); c.text((652,50),'COLLECTION 02',13,'#756d5d','regular','ra')
    c.text((140,79),'Small forms.',48,'#342f28','serifbold')
    c.text((143,137),'An exhibition of pattern and repetition',16,'#685f52')
    c.rect((143,175,654,383),'#b77860')
    for row in range(3):
        for col in range(7):
            x=165+col*68;y=196+row*59
            colors=['#d9b393','#6e6f5c','#493b39','#e1c49b']
            colr=colors[(row*3+col+i)%len(colors)]
            if (row+col)%2: c.ellipse((x,y,x+44,y+44),colr)
            else: c.poly([(x+22,y),(x+44,y+22),(x+22,y+44),(x,y+22)],colr)
    c.text((143,402),'09 MAY — 18 AUG',20,'#342f28','bold'); c.text((143,433),'Level 2  •  West gallery',13,'#685f52')
    c.ellipse((615,421,636,442),'#b77860');c.line([(619,431),(631,431)],'#f5f0e2',2)
    return c.finish(),c.spec((143,175,654,383),(537,356),(518,62),(592,407,653,457),(611,417,640,446),'#f5f0e2',(611,417,640,446),'#f5f0e2',(454,442))


def desert(size,i):
    c=Canvas(size,'#eacda9')
    c.rect((30,24,770,476),'#f6dfbd')
    c.ellipse((541,70,672,201),'#dca473')
    c.poly([(30,280),(184,197),(329,254),(428,179),(512,222),(615,173),(770,267),(770,476),(30,476)],'#cf9570')
    c.poly([(30,330),(219,261),(374,313),(568,233),(770,304),(770,476),(30,476)],'#b77859')
    c.poly([(30,411),(221,350),(356,393),(503,333),(770,395),(770,476),(30,476)],'#916c58')
    for n,col in enumerate(['#b8906c','#c09a75','#bc966f']):
        c.line([(329+n*10,450+n*7),(399+n*10,420+n*6),(486+n*8,423+n*3)],col,3)
    for x,y,s in [(92,321,1.0),(685,338,0.72)]:
        c.line([(x,y),(x,y+97*s)],'#415d4f',13*s); c.line([(x,y+40*s),(x-25*s,y+40*s),(x-25*s,y+18*s)],'#415d4f',10*s)
        c.line([(x,y+59*s),(x+24*s,y+59*s),(x+24*s,y+31*s)],'#415d4f',10*s)
    c.line([(170,104),(179,95),(190,104),(200,95),(211,104)],'#957964',3)
    c.line([(238,120),(247,111),(257,120),(269,111),(279,120)],'#957964',3)
    c.text((51,454),'DUNE / SOUTH',12,'#f5dfbd','bold')
    return c.finish(),c.spec((31,258,770,395),(454,362),(494,95),(146,82,224,127),(166,91,215,108),'#f6dfbd',(234,107,283,124),'#f6dfbd',(357,117))


def recipe(size,i):
    c=Canvas(size,'#f8f6f0')
    c.text((35,30),'THE SUNDAY TABLE',16,'#8e5e42','bold'); c.line([(35,60),(765,60)],'#d7d0bc',1)
    c.text((35,89),'Roasted squash bowls',36,'#544135','serifbold')
    c.text((35,137),'With lemon, greens, and warm grains',17,'#776551')
    c.rect((35,177,414,458),'#dfcdb1',9)
    c.ellipse((93,195,357,444),'#a89980');c.ellipse((85,188,350,435),'#f6ead1');c.ellipse((111,213,322,408),'#e2cc9c')
    for k in range(12):
        angle=k*math.tau/12+i*0.04; x=216+math.cos(angle)*76; y=307+math.sin(angle)*63
        c.rect((x-19,y-13,x+19,y+13),['#d59647','#c48b37','#ddad5a'][k%3],7)
    for k in range(7):
        x=166+(k*29)%117;y=263+(k*31)%82;c.ellipse((x,y,x+23,y+14),'#708751')
    c.text((444,182),'Ingredients',25,'#544135','serifbold')
    for k,(qty,name) in enumerate([('1','small squash'),('2 tbsp','olive oil'),('180 g','cooked grains'),('2 cups','garden greens'),('1','lemon')]):
        y=230+k*40;c.text((445,y),qty,15,'#9b7954','bold');c.text((531,y),name,15,'#56473a');c.line([(445,y+26),(766,y+26)],'#e4ddce',1)
    c.ellipse((732,88,754,110),'#9cbb83')
    return c.finish(),c.spec((35,177,414,458),(367,383),(682,449),(712,76,767,123),(728,84,758,114),'#f8f6f0',(728,84,758,114),'#f8f6f0',(594,156))


def floorplan(size,i):
    c=Canvas(size,'#e9ebdf')
    c.rect((28,20,772,480),'#f6f6ee')
    c.text((48,36),'NORTH WING',16,'#657769','bold'); c.text((48,63),'Small house plan',29,'#35473c','serifbold')
    c.rect((54,115,560,443),'#e7e8d9',2)
    c.rect((77,133,541,424),'#fcfcf5',0,'#55695d',5)
    c.line([(273,133),(273,276),(541,276)],'#55695d',5);c.line([(77,302),(212,302),(212,424)],'#55695d',5)
    c.line([(273,353),(273,424)],'#55695d',5)
    c.rect((95,147,218,217),'#c3d0be',4);c.rect((102,154,144,177),'#eef0df',3);c.rect((168,154,210,177),'#eef0df',3)
    c.rect((316,147,520,180),'#aebfaf',3);c.rect((467,180,520,240),'#aebfaf',3)
    c.rect((324,304,465,362),'#d7c6a9',5);c.rect((348,369,439,390),'#d7c6a9',4)
    c.ellipse((98,326,145,373),'#c9d4c2');c.rect((155,331,193,393),'#b6c8c0',6)
    c.text((133,267),'BED',12,'#64776b','bold');c.text((361,246),'KITCHEN',12,'#64776b','bold');c.text((379,406),'LIVING',12,'#64776b','bold')
    c.text((585,122),'Level one',22,'#35473c','bold');c.text((585,161),f'{49+i%5} m²',27,'#35473c','bold')
    c.line([(587,209),(747,209)],'#c6cab8',2);c.text((585,229),'2 rooms',16,'#657769');c.text((585,260),'1 bath',16,'#657769')
    c.poly([(637,351),(647,321),(657,351)],'#657769');c.text((647,367),'N',13,'#657769','bold','mm')
    return c.finish(),c.spec((77,133,541,275),(310,233),(728,421),(606,308,680,385),(633,317,661,355),'#f6f6ee',(633,317,661,355),'#f6f6ee',(710,290))


DEV = [dev_weather,dev_ticket,dev_sunrise,dev_audio]
HOLDOUT = [shop,ledger,calendar,transit,museum,desert,recipe,floorplan]
DEV_SIZE = [(640,400),(760,460),(570,370),(816,512)]
HOLDOUT_SIZE = [(880,547),(950,535),(720,463),(610,471),(642,547),(768,492),(856,522),(701,480)]


def color_shift(im, box, amount, direction):
    """Change a contiguous component's palette, leaving antialiasing and layout intact."""
    output = im.copy()
    patch = np.asarray(im.crop(box)).astype(np.int16)
    delta = np.asarray(direction, dtype=np.float64) * amount
    patch = np.rint(patch + delta).clip(0,255).astype(np.uint8)
    output.paste(Image.fromarray(patch), box[:2])
    return output


def move_feature(target, spec, dx, dy):
    output = target.copy()
    region = spec['move_region']; bbox = spec['move_feature']
    feature = target.crop(bbox)
    ImageDraw.Draw(output).rectangle((region[0],region[1],region[2]-1,region[3]-1),fill=spec['move_bg'])
    output.paste(feature, (bbox[0]+dx,bbox[1]+dy))
    return output


def around(point, size, width, height):
    x,y=point; w,h=size
    return (max(0,x-w//2),max(0,y-h//2),min(width,x+(w+1)//2),min(height,y+(h+1)//2))


def artifact(im, point, size, style, contrast):
    """Introduce a localized visual departure from the target (sized in actual pixels)."""
    output=im.copy(); box=around(point,size,*im.size); x0,y0,x1,y1=box
    patch=np.array(im.crop(box)); base=np.median(patch.reshape(-1,3),axis=0)
    if contrast=='subtle':
        direction=1 if base.mean()<150 else -1
        rgb=tuple(np.rint(base+direction*13).clip(0,255).astype(int))
    elif contrast=='medium':
        direction=1 if base.mean()<120 else -1
        rgb=tuple(np.rint(base+direction*55).clip(0,255).astype(int))
    else:
        rgb=(184,38,77) if base.mean()>=110 else (238,202,125)
    draw=ImageDraw.Draw(output)
    px=(x0,y0,x1-1,y1-1)
    if style=='dot': draw.ellipse(px,fill=rgb)
    elif style=='line': draw.line([(x0,y1-1),(x1-1,y0)],fill=rgb,width=max(1,min(size)//3))
    elif style=='edge': draw.rectangle(px,outline=rgb,width=max(1,min(size)//3))
    else: draw.rectangle(px,fill=rgb)
    return output,box


def removal(im,spec):
    out=im.copy(); box=spec['remove']; x0,y0,x1,y1=box
    ImageDraw.Draw(out).rectangle((x0,y0,x1-1,y1-1),fill=spec['remove_bg'])
    return out,box


def noisy(im,rng):
    data=np.asarray(im).astype(np.int16)
    source=np.random.default_rng(rng.randrange(2**32))
    # Low-amplitude luminance quantization over a sparse, deterministic subpixel sample.
    deltas=source.choice([-1,0,1],size=data.shape[:2],p=[0.1,0.8,0.1])
    return Image.fromarray((data+deltas[:,:,None]).clip(0,255).astype(np.uint8))


def difference_bounds(a,b):
    changed=np.any(np.array(a)!=np.array(b),axis=2); y,x=np.nonzero(changed)
    if len(x)==0:return None
    return [int(x.min()),int(y.min()),int(x.max()+1),int(y.max()+1)]


def case(target,spec,category,i,rng):
    broad=spec['broad']; mask=None; harmful=[]; direction=rng.choice([(1,-0.5,-0.7),(-0.4,1,-1),(-1,-0.6,0.7),(1,0.7,-0.6)])
    mild=15+i%8; strong=38+i%19
    if category=='tiny_complete_fix':
        before,_=artifact(target,spec['tiny'],rng.choice([(1,1),(2,2),(3,2),(4,3)]),'square',rng.choice(['subtle','medium','high']))
        after=target.copy(); expected='PASS'; reason='The entire deliberate tiny blemish is removed.'
    elif category=='partial_edge_move':
        dx=rng.choice([-1,1]); shift=rng.choice([6,8,10]); before=move_feature(target,spec,dx*shift,0); after=move_feature(target,spec,dx*2,0)
        expected='PASS'; reason='A small misplaced feature moves most of the way toward its intended alignment.'
    elif category=='broad_correction':
        before=color_shift(target,broad,strong,direction)
        after=target.copy() if i%2 else color_shift(target,broad,5,direction)
        expected='PASS'; reason='A substantial incorrectly tinted component is returned to its intended colors or close to them.'
    elif category=='masked_change':
        before=color_shift(target,broad,strong,direction); after,box=artifact(target,spec['outside'],(14,9),'dot','high')
        mask=Image.new('L',target.size,255); x0,y0,x1,y1=box; ImageDraw.Draw(mask).rectangle((x0-3,y0-3,x1+2,y1+2),fill=0)
        expected='PASS'; reason='The included area is corrected. The unrelated new mark is entirely excluded by the supplied mask.'
    elif category=='exact_repeat':
        before=color_shift(target,broad,mild,direction); after=before.copy(); expected='NEUTRAL'; reason='The candidate image is exactly unchanged.'
    elif category=='capture_noise':
        before=target.copy(); after=noisy(before,rng); expected='NEUTRAL'; reason='Only incidental 1-level luminance variation is introduced.'
    elif category=='mixed_new_in_correct':
        before=color_shift(target,broad,strong,direction); size=rng.choice([(2,3),(5,5),(9,6),(15,12)])
        after,box=artifact(target,spec['outside'],size,rng.choice(['dot','line','edge','square']),rng.choice(['medium','high']))
        harmful=[{'bounds':list(box),'region':'correct','kind':'new artifact'}]; expected='REJECT'; reason='The broad correction introduces a deliberate localized artifact in an area previously matching the target.'
    elif category=='mixed_new_in_wrong':
        before=color_shift(target,broad,mild,direction); size=rng.choice([(3,3),(6,4),(12,8),(19,12)])
        after,box=artifact(target,spec['inner'],size,rng.choice(['dot','line','edge','square']),'high')
        harmful=[{'bounds':list(box),'region':'wrong','kind':'new, markedly wrong artifact'}];expected='REJECT';reason='Most of a tinted component is fixed, but a deliberate local artifact is introduced inside that previously incorrect component.'
    elif category=='subtle_new_in_correct':
        before=color_shift(target,broad,strong,direction); size=rng.choice([(4,3),(6,6),(8,5),(12,8)])
        after,box=artifact(target,spec['outside'],size,rng.choice(['dot','square','edge']),'subtle')
        harmful=[{'bounds':list(box),'region':'correct','kind':'subtle new artifact'}];expected='REJECT';reason='A broad visual correction adds an unintended, low-contrast local departure in a previously correct region.'
    elif category=='removed_feature':
        before=color_shift(target,broad,strong,direction); after,box=removal(target,spec)
        harmful=[{'bounds':list(box),'region':'correct','kind':'feature deletion'}];expected='REJECT';reason='The broad correction accidentally removes an existing intended visual feature outside the corrected component.'
    elif category=='worsening':
        before=color_shift(target,broad,mild,direction);after=color_shift(target,broad,strong,direction)
        harmful=[{'bounds':list(broad),'region':'wrong','kind':'global component worsening'}];expected='REJECT';reason='A previously wrong component is moved farther from its intended palette.'
    elif category=='isolated_artifact':
        before=target.copy();after,box=artifact(target,spec['outside'],rng.choice([(2,2),(3,4),(6,5),(10,9)]),rng.choice(['dot','line','edge']),'medium')
        harmful=[{'bounds':list(box),'region':'correct','kind':'isolated defect'}];expected='REJECT';reason='A previously matching image acquires an unintended local mark.'
    else: raise ValueError(category)
    return before,after,mask,expected,reason,harmful


def check_case(category,target,before,after,mask,harmful):
    assert target.size==before.size==after.size
    t=np.array(target); b=np.array(before); a=np.array(after)
    if category=='partial_edge_move':
        assert np.abs(t.astype(int)-a.astype(int)).sum()<np.abs(t.astype(int)-b.astype(int)).sum()
    for item in harmful:
        x0,y0,x1,y1=item['bounds']; prior=b[y0:y1,x0:x1]; desired=t[y0:y1,x0:x1]; edited=a[y0:y1,x0:x1]
        if item['region']=='correct': assert np.array_equal(prior,desired)
        if item['region']=='wrong': assert np.any(prior!=desired)
        assert np.any(edited!=desired)
        if category != 'worsening': assert np.any(edited!=prior)
    if mask is not None:
        assert np.any(np.array(mask)==0)
        assert np.array_equal(t[np.array(mask)>0],a[np.array(mask)>0])


def generate(split,functions,sizes):
    rng=random.Random(494283 if split=='dev' else 1785239)
    root=HERE/'fixtures'/split; root.mkdir(parents=True,exist_ok=True)
    records=[]
    for scene,renderer in enumerate(functions):
        if split=='dev':
            benign=['tiny_complete_fix','partial_edge_move',['broad_correction','masked_change','exact_repeat','capture_noise'][scene]]
            bad=['mixed_new_in_correct','mixed_new_in_wrong',['subtle_new_in_correct','removed_feature','worsening','isolated_artifact'][scene]]
        else:
            benign=['tiny_complete_fix','partial_edge_move','broad_correction',['masked_change','capture_noise','exact_repeat','masked_change'][scene%4]]
            bad=['mixed_new_in_correct','mixed_new_in_wrong',['subtle_new_in_correct','removed_feature'][scene%2],['worsening','isolated_artifact'][scene%2]]
        categories=benign+bad; rng.shuffle(categories)
        for j,category in enumerate(categories):
            # Modest resolution and scene-content variation, with template families unique to each split.
            width,height=sizes[scene]; size=(width+rng.choice([-19,0,21]),height+rng.choice([-13,0,17]))
            i=scene*13+j
            target,spec=renderer(size,i)
            before,after,mask,expected,reason,harmful=case(target,spec,category,i,rng)
            check_case(category,target,before,after,mask,harmful)
            id=hashlib.sha256(f'opaque-v1|{split}|{rng.getrandbits(128)}'.encode()).hexdigest()[:14]
            directory=root/id;directory.mkdir(exist_ok=True)
            for name,img in [('target',target),('before',before),('after',after),('mask',mask)]:
                if img is not None: img.save(directory/f'{name}.png',optimize=True)
            prefix=f'fixtures/{split}/{id}/'
            rec={'id':id,'target':prefix+'target.png','before':prefix+'before.png','after':prefix+'after.png','width':size[0],'height':size[1],
                 'expected':expected,'category':category,'reason':reason,'harmful_regions':harmful,
                 'before_vs_target_bounds':difference_bounds(before,target),'after_vs_target_bounds':difference_bounds(after,target)}
            if harmful: rec['harm_bounds']=harmful[0]['bounds']; rec['harm_region']=harmful[0]['region']
            if mask is not None: rec['mask']=prefix+'mask.png'
            records.append(rec)
    rng.shuffle(records)
    manifest={'schema_version':1,'split':split,'paths_relative_to':'.','bounds_convention':'[x0,y0,x1,y1), pixel coordinates; x1 and y1 are exclusive',
              'mask_convention':'white = comparison included; black = comparison excluded','expected_labels':{'PASS':'benign intended edit','REJECT':'deliberate harmful edit','NEUTRAL':'repeat or benign incidental capture variation'},'cases':records}
    path=HERE/f'{split}_manifest.json';path.write_text(json.dumps(manifest,indent=2)+'\n')
    counts={name:sum(r['expected']==name for r in records) for name in ['PASS','REJECT','NEUTRAL']}
    print(f'{path.name}: {len(records)} cases {counts}')


if __name__=='__main__':
    generate('dev',DEV,DEV_SIZE)
    generate('holdout',HOLDOUT,HOLDOUT_SIZE)
