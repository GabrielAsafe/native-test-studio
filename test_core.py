import tempfile, unittest
from pathlib import Path
from core import *

FEATURE='''Feature: Inventory
  Scenario: Insert
    Given I am on the inventory page
    When I tap "Insert"
    And I enter a product
    Then I see a product
  Scenario: Again
    Given I am on the inventory page
    Then I see a product
'''
XML=b'''<hierarchy rotation="0"><node class="android.widget.FrameLayout" bounds="[0,0][100,200]"><node resource-id="app:id/button" class="android.widget.Button" bounds="[10,20][90,60]" text="Insert"/><node resource-id="app:id/item" text="First" bounds="[0,70][100,100]"/><node resource-id="app:id/item" text="Second" bounds="[0,100][100,130]"/><node class="android.widget.TextView" text="O'Brien &quot;test&quot;" bounds="[0,130][100,160]"/><node class="android.widget.TextView" bounds="[0,160][100,180]"/><node class="android.widget.TextView" bounds="[0,180][100,200]"/></node></hierarchy>'''

def mapping():
    return {s.text:[{'kind':'wait','value':'0.5'}] for s in parse_feature(FEATURE)}

class Tests(unittest.TestCase):
    def test_parser(self):
        s=parse_feature(FEATURE); self.assertEqual(len(s),6); self.assertEqual(s[2].keyword,'When'); self.assertEqual(s[0].text,s[4].text)
    def test_portuguese(self):
        s=parse_feature('# language: pt\nFuncionalidade: X\nCenário: A\nDado algo\nE outro\nEntão fim'); self.assertEqual([x.keyword for x in s],['Given','Given','Then'])
    def test_unsupported(self):
        for extra in ('Scenario Outline: X','Examples:','|x|','"""'):
            with self.assertRaises(StudioError): parse_feature(FEATURE+'\n'+extra)
    def test_hover_and_unique(self):
        h=Hierarchy(XML); hits=h.hits(20,30); self.assertEqual(hits[0].attrs['resource-id'],'app:id/button'); self.assertEqual(len(hits),2)
        for n in h.nodes:
            xp,_=h.locator(n); self.assertEqual(h.matches(xp),[n])
    def test_quotes(self):
        h=Hierarchy(XML); n=h.hits(10,140)[0]; self.assertEqual(h.matches('//*[@text='+xpath_literal(n.attrs['text'])+']'),[n])
        self.assertEqual(groovy_string("a'b\\c$"),"'a\\'b\\\\c$'")
    def test_export(self):
        m=mapping(); m['I see a product']=[{'kind':'verify visible','xpath':"//*[@text='produto1']"}]; code=generate(FEATURE,m)
        self.assertEqual(code.count('public void step_'),4); self.assertIn('verifyElementVisible',code); self.assertIn('\\\\Q',code); self.assertIn('sleep(500L)',code)
        with tempfile.TemporaryDirectory() as d:
            f,g,r=export_project(d,FEATURE,m,'US3Generated','repo','US3'); self.assertEqual(f.read_text(),FEATURE); self.assertEqual(g.read_text(),code); self.assertIn('Include/features/US3.feature',r.read_text())
            with self.assertRaises(StudioError): export_project(d,FEATURE,m,'US3Generated','repo','US3')
    def test_missing_and_invalid(self):
        with self.assertRaises(StudioError): generate(FEATURE,{})
        with self.assertRaises(StudioError): validate_action({'kind':'tap','xpath':'//*['})
        with self.assertRaises(StudioError): validate_action({'kind':'wait','value':'nan'})
    def test_all_actions(self):
        for kind in ACTIONS:
            a={'kind':kind,'xpath':'//*[@text="test"]','value':'1' if kind=='wait' else 'com.example.test' if kind=='launch' else 'text'}
            self.assertTrue(groovy_action(a))
    def test_launch_signature(self):
        self.assertEqual(groovy_action({'kind':'launch','value':'com.example.app'}),"Mobile.startExistingApplication('com.example.app')")
    def test_fake_device_actions(self):
        class Fake(Device):
            def __init__(self): self.taps=[]
            def tree(self): return Hierarchy(XML)
            def tap(self,x,y): self.taps.append((x,y))
        d=Fake(); d.execute({'kind':'tap','xpath':'//*[@text="Insert"]'}); self.assertEqual(d.taps,[(50,40)])
        d.execute({'kind':'verify visible','xpath':'//*[@text="First"]'}); d.execute({'kind':'verify absent','xpath':'//*[@text="missing"]'})
        with self.assertRaises(StudioError): d.execute({'kind':'tap','xpath':'//*[@resource-id="app:id/item"]'})

if __name__=='__main__': unittest.main()
