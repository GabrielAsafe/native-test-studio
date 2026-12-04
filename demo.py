#!/usr/bin/env python3
"""Create a fresh native project. Offline demo runs Groovy and Cucumber without Android."""
import argparse
from pathlib import Path
import project as p

def create(dest):
    root=p.new_project(dest)
    f=root/'Include/features/Smoke.feature'
    p.atomic(f,'''Feature: Native smoke
  Scenario: Real Groovy calculation
    Given I have 2 products
    When I add 3 products
    Then the total is 5 products
''')
    p.atomic(root/'Include/scripts/groovy/repo/Smoke.groovy','''package repo
import io.cucumber.java.en.Given
import io.cucumber.java.en.When
import io.cucumber.java.en.Then
class Smoke {
    int total
    @Given("I have {int} products")
    void start(int value) {
        total = value
    }
    @When("I add {int} products")
    void add(int value) {
        total += value
    }
    @Then("the total is {int} products")
    void verify(int value) {
        assert total == value
    }
}
''')
    p.atomic(p.create_case(root,'TC01_Groovy'),'''import com.kms.katalon.core.util.KeywordUtil
int total = 0
for (int i = 1; i <= 5; i++) { total += i }
assert total == 15
KeywordUtil.logInfo("Groovy OK: ${total}")
''')
    p.create_case(root,'TC02_Cucumber',f)
    p.create_suite(root,'Smoke',['Test Cases/TC01_Groovy.tc','Test Cases/TC02_Cucumber.tc'])
    p.atomic(p.create_case(root,'TC03_Android'),'''import com.kms.katalon.core.mobile.keyword.MobileBuiltInKeywords as Mobile
import com.kms.katalon.core.testobject.MobileTestObject
import com.kms.katalon.core.enums.mobile.LocatorStrategy
import com.kms.katalon.core.model.FailureHandling
import static com.kms.katalon.core.testobject.ObjectRepository.findTestObject

Mobile.startExistingApplication('com.simpdabelle.smartpantry')
sleep(3000)
MobileTestObject button = new MobileTestObject('add-product-button')
button.setLocatorStrategy(LocatorStrategy.XPATH)
button.setLocatorValue(LocatorStrategy.XPATH, "//*[@resource-id='add-product-button' or @resource-id='com.simpdabelle.smartpantry:id/add-product-button']")
Mobile.tap(button,10)
Mobile.verifyElementVisible(findTestObject('AutoReact/Inventory/manual-insertion-button'),10)
''')
    p.make_object(root,'AutoReact/Inventory/manual-insertion-button',p.testid_xpath('manual-insertion-button','com.simpdabelle.smartpantry'))
    return root
if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('destination',type=Path);print(create(ap.parse_args().destination))
