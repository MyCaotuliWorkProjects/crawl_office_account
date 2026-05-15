#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
通用 Selenium 图文 uid 化爬虫
换站 → 改 CURRENT_SITE / SITE_CONFIG
"""
from selenium.common.exceptions import TimeoutException
import traceback

import sys
import os, re, time, json, hashlib, requests
from urllib.parse import urljoin
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import NoSuchElementException
from bs4 import BeautifulSoup
from selenium import webdriver
from selenium.webdriver.firefox.service import Service
from selenium.webdriver.firefox.options import Options
import csv
import re
#1.强制UTF-8输出
sys.stdout.reconfigure(encoding='utf-8')
# log_fp = open('crwal_log.log', 'a', encoding='utf-8')
# 1. 浏览器路径
firefox_path = r"C:\Program Files\Mozilla Firefox\firefox.exe"

# 2. 驱动路径（你的实际路径）
driver_path = r"C:\Users\A2\Downloads\geckodriver-v0.35.0-win64\geckodriver.exe"

# 3. 选项
options = Options()
options.binary_location = firefox_path
# options.add_argument("--headless")  # 需要无头再取消注释

# 4. 启动
# service = Service(driver_path)
# driver = webdriver.Firefox(service=service, options=options)
os.makedirs("images", exist_ok=True)

# ---------------- 配置区 ----------------
SITE_CONFIG = {
    "weixin_sogou": {
        "list_container": ".news-list li",
        "list_link": "h3 a",
        "next_page": "//a[@id='sogou_next']",
        "article_container": "#js_content",
        "img_src": "data-src",
        "title": "#activity-name",
        "pagebar": "pagebar_container",          
        "pages": "a[id^='sogou_page_']",
        "author": "#js_name",
        "publish_time": "#publish_time", 
        "publish_city": "#js_ip_wording",           
    }
}
CURRENT_SITE = "weixin_sogou"
CFG = SITE_CONFIG[CURRENT_SITE]
SEARCH_KEY = "GBD DESIGN"
# ---------------------------------------
def is_captcha_page(driver):
    """返回 True 说明当前被验证码拦截"""
    src = driver.page_source
    keys = ["VerifyCode", "验证码", "验证码错误", "点击【", "weixin.sogou.com"]
    return any(k in src for k in keys)


def url2uid(url: str) -> str:
    return hashlib.md5(url.encode()).hexdigest()[:16]

def download_img(url: str) -> str:
    ext = os.path.splitext(url)[-1] or ".jpg"
    fname = url2uid(url) + ext
    fpath = os.path.join("images", fname)
    if not os.path.exists(fpath):
        with requests.get(url, stream=True, timeout=20) as r:
            r.raise_for_status()
            with open(fpath, "wb") as fh:
                for chunk in r.iter_content(1024):
                    fh.write(chunk)
    return fname

def process_article(driver, url):
    driver.get(url)
    WebDriverWait(driver, 15).until(
        EC.presence_of_element_located((By.CSS_SELECTOR, CFG["article_container"]))
    )
    driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
    time.sleep(2)

    soup = BeautifulSoup(driver.page_source, "lxml")
    content = soup.select_one(CFG["article_container"])   # ← 提前到这里
    print(f'当前URL：{driver.current_url}')
    print('-------------------------------------------------------------------------------------------------------------------------------------')
    print(f'当前页面HTML内容：{driver.page_source}') 
    print('-------------------------------------------------------------------------------------------------------------------------------------')
    if content is None:
        raise RuntimeError("正文容器未找到")
    # ---------- 解析字段 ----------
    title = soup.select_one(CFG["title"])
    title = title.get_text(strip=True) if title else ""

    author = soup.select_one(CFG["author"])
    author = author.get_text(strip=True) if author else ""

    pub_time = soup.select_one(CFG["publish_time"])
    pub_time = pub_time.get_text(strip=True) if pub_time else ""

    city = soup.select_one(CFG["publish_city"])
    city = city.get_text(strip=True) if city else ""
    for tag in content.find_all(True):
        txt = tag.get_text()
        if txt:
            print(f"<{tag.name} class='{tag.get('class')}' id='{tag.get('id')}'>: {txt[:30]}...")

    # 1. 先把所有 img 替换成占位字符串
    img_place_holder = {}
    for idx, img in enumerate(content.find_all("img")):
        img_url = img.get(CFG["img_src"]) or img.get("src")
        if not img_url:
            img.decompose()
            continue
        img_url = urljoin(url, img_url)
        local = download_img(img_url)
        uid = local.split(".")[0]
        ph = f"{{img_uid_{uid}}}"          # 用一个不会重复的文字串占位
        img_place_holder[ph] = f'<img uid="{uid}">'
        img.replace_with(ph)               # 替换成普通字符串

    #去掉所有标签属性只保留标签名
    for tag in content.find_all(True):
        tag.attrs = {}
    # 2. 欢还原图片站位
    html_fragment = str(content)

    # 3. 把占位字符串还原成 <img uid="xxx">
    for ph, tag in img_place_holder.items():
        html_fragment = html_fragment.replace(ph, tag)

    # 4. 处理纯文本,保留图片占位符和换行
    # 先把<img uid ="xxx"> 保护起来
    img_holder_re = re.compile(r'<img uid="([a-z0-9]{16})">')
    protected = img_holder_re.sub(lambda m: f"{{IMG_{m.group(1)}}}", html_fragment)
    
    #---按原HTML生成带\n的纯文本----
    soup_tmp = BeautifulSoup(protected, "lxml")
    text_chunks = []

    for node in soup_tmp.descendants:
        if node.name == "br":
            text_chunks.append("\n")
        elif node.name == "p":
            text_chunks.append("\n")
        elif isinstance(node, str):
            if node.strip():  #非空串
                text_chunks.append(node.strip())
        elif 'IMG' in (node.string or ''):  #占位符
            text_chunks.append(str(node))
    
    pure_text = ''.join(text_chunks).replace('\n\n', '\n')  #合并多余换行

    # 去掉其他标签,保留换行
    # pure_text = re.sub(r"<[^>]+>", "", protected)  # 去掉其他标签
    # 分割成行并保持换行符
    pure_text_lines = pure_text.splitlines(keepends=True)

    return title, author, pub_time, city, pure_text_lines, html_fragment

def get_max_page(driver):
    try:
        #找到 页码条
        pagebar = driver.find_element(By.ID,CFG["pagebar"])
        #获取所有数字页码链接
        pages = pagebar.find_elements(By.CSS_SELECTOR,CFG["pages"])
        nums = [int(a.text) for a in pages if a.text.isdigit()]
        return max(nums) if nums else 1
    except Exception as e:
        print(f"获取最大页码失败：{e}")
        return 1
def crawl():
    driver = webdriver.Firefox(service=Service(driver_path), options=options)
    base_url = f"https://weixin.sogou.com/weixin?query={SEARCH_KEY}&type=2&ie=utf8&page="
    # driver.get(f"https://weixin.sogou.com/weixin?query={SEARCH_KEY}&type=2&ie=utf8")
    csv_file = "articles.csv"
    with open(csv_file, "w", newline="", encoding="utf-8") as cf:
        writer = csv.writer(cf, quoting=csv.QUOTE_NONNUMERIC) 
        # 写入csv表头
        writer.writerow(["标题", "作者", "发布时间", "城市", "纯文本内容", "HTML内容"])

        page = 1
        while True:
            print(f"========== 第 {page} 页 ==========")
            driver.get(base_url + str(page))
            #-------------验证码检查------------
            if is_captcha_page(driver):
                print("##########################################################遇到验证码页面，请先去网页完成验证，已暂停.... ###############################################################################")
                # print(driver.page_source) 打印整个网页源码
                print("u验证后按回车继续...")
                input()  #阻塞，等人敲回车
                #重新加载当前页再继续
                while  True:
                    driver.get(base_url + str(page))
                    time.sleep(2)
                    if not is_captcha_page(driver):
                        break
                    print("验证似乎仍未通过，请再次验证...")
                    input()  #阻塞，等人敲回车


               
            # 等列表出现
            WebDriverWait(driver, 15).until(
                EC.presence_of_element_located((By.CSS_SELECTOR, CFG["list_container"]))
            )
            links = [
                a.get_attribute("href")
                for a in driver.find_elements(
                    By.CSS_SELECTOR, f"{CFG['list_container']} {CFG['list_link']}"
                )
            ]
     
               
            for idx, link in enumerate(links, 1):
                try:
                    
                    title,  author, pub_time, city , pure_text, html_fragment= process_article(driver, link)
                    # 1. 先把列表拼成字符串
                    text_with_real_newlines = "".join(pure_text)
                    # 2. 把“真正的换行符”转成字面量 \n
                    text_as_literal = text_with_real_newlines.replace("\n", "\\n")
                    #写入csv
                    writer.writerow([title, author, pub_time, city, text_as_literal, html_fragment]) #用这个''.join(pure_text)保留换行符
                    # writer.writerow([title, author, pub_time, city,  html_fragment, pure_text])
                    # print(f"[{idx}] 文章已采集：{title[:30]}... → OK")
                    # print("正文前 200 字（调试用）：\n" + pure_text[:200] + "...")
                except Exception as e:
                    traceback.print_exc()  
                    print(f"  [{idx}] 失败：{ link}")
                    continue
            
            if len(links) == 0:
                print("没有更多的文章，爬取结束。")
                break

            page += 1  # 增加页码
            time.sleep(3)
            # # 尝试翻页
            # try:
            #     WebDriverWait(driver, 10).until(EC.element_to_be_clickable((By.XPATH, CFG["next_page"])))
            #     next_btn = driver.find_element(By.XPATH, CFG["next_page"])  
            #     driver.execute_script("arguments[0].click();", next_btn)
            #     time.sleep(3)
            #     page += 1
            # except TimeoutException:
            #     print("下一页按钮未加载出来，爬取结束。")
            #     break
            # except NoSuchElementException:
            #     print("找不到下一页按钮，爬取结束。")
            #     break

        driver.quit()

   
            

if __name__ == "__main__":
    crawl()
    # log_fp.close()